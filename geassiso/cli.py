"""CLI Geass-ISO. Disk sumber hanya dibaca."""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from . import capture, disks, isobuild, winver


def _gb(n):
    return f"{n / 1024 ** 3:.1f} GB"


def load_disk(args):
    if args.disk_json:
        raw = json.loads(Path(args.disk_json).read_text())
        parts = [disks.Partition(**p) for p in raw.pop("partitions")]
        return disks.Disk(partitions=parts, **raw)
    for d in disks.list_disks():
        if d.path == args.disk:
            return d
    sys.exit(f"Disk {args.disk} tidak ditemukan (hanya disk GPT yang didukung).")


def cmd_disks(args):
    for d in disks.list_disks():
        print(f"{d.path}  {d.model or '-'}  {_gb(d.size)}  {d.pttype}")
        for p in d.partitions:
            lock = "otomatis" if p.kind in disks.LOCKED_KINDS else ""
            print(f"  {p.index}  {p.kind:<8} {p.fs or '-':<6} {_gb(p.size):>10}  {p.label or '-':<14} {lock}")


def cmd_detect(args):
    disk = load_disk(args)
    found = []
    for p in disk.partitions:
        if p.kind == "data" and p.fs == "ntfs":
            info = winver.detect(p.path)
            if info:
                found.append(info)
    print(json.dumps(found))


def select_items(disk, wanted, allow_mounted=False):
    items = []
    for p in disk.partitions:
        locked = p.kind in disks.LOCKED_KINDS
        if p.kind == "other" or not (locked or p.index in wanted):
            continue
        if p.kind == "data" and p.mounted and not allow_mounted:
            sys.exit(f"Partisi {p.index} sedang terpasang. Lepaskan dulu agar capture konsisten (atau --allow-mounted).")
        has_data = p.kind in ("data", "recovery")
        if has_data and p.fs != "ntfs" and p.kind == "recovery":
            has_data = False  # Recovery kosong atau tak dikenal: dibuat ulang tanpa isi saat restore
        if has_data and p.fs != "ntfs":
            sys.exit(f"Partisi {p.index} ({p.fs or 'tanpa sistem berkas'}) tidak didukung: hanya NTFS.")
        items.append({"index": p.index, "kind": p.kind, "label": p.label, "size_bytes": p.size,
                      "fs": p.fs, "path": p.path, "wim": f"p{p.index}.wim" if has_data else None})
    return items


def cmd_build(args):
    disk = load_disk(args)
    wanted = {int(x) for x in args.parts.split(",") if x}
    unknown = wanted - {p.index for p in disk.partitions}
    if unknown:
        sys.exit(f"Partisi tidak ada: {sorted(unknown)}")
    items = select_items(disk, wanted, args.allow_mounted)
    if not any(it["kind"] == "data" and it["wim"] for it in items):
        sys.exit("Tidak ada partisi data yang dipilih. ISO tanpa data Windows tidak ada gunanya.")
    emit = _emitter(args.machine)
    emit("info", f"Sumber {disk.path} (hanya dibaca): {disk.model or '-'} {_gb(disk.size)}")
    for it in items:
        emit("info", f"  partisi {it['index']} {it['kind']:<8} {_gb(it['size_bytes']):>10} -> {it['wim'] or 'metadata'}")
    out = Path(args.out)
    if out.exists() and not args.overwrite:
        sys.exit(f"{out} sudah ada. Pakai nama lain atau --overwrite.")
    if Path(args.template).is_dir():
        try:
            isobuild.check_template(args.template)  # gagal cepat, sebelum capture yang lama
        except RuntimeError as e:
            sys.exit(str(e))
    if args.dry_run:
        return
    # Folder kerja milik proses ini saja. Isi folder --work yang sudah ada tidak pernah disentuh.
    base = Path(args.work) if args.work else None
    if base:
        base.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="geassiso-", dir=base))
    wim_dir = work / "wims"
    wim_dir.mkdir()
    partial = out.with_name(out.name + ".partial")  # ISO lama aman sampai ISO baru lengkap
    ok = False
    try:
        for it in items:
            if not it["wim"]:
                continue
            emit("stage", f"capture {it['index']}")
            last = [-1]

            def prog(pct, last=last):
                if pct != last[0]:
                    emit("pct", str(pct))
                last[0] = pct
            wim = str(wim_dir / it["wim"])
            capture.capture_partition(it["path"], wim, it["label"] or f"p{it['index']}",
                                      str(work / "excl.conf"), compress=args.compress, on_progress=prog,
                                      on_phase=lambda t: emit("info", t))
            emit("info", f"Memverifikasi {it['wim']} ...")
            capture.verify_wim(wim)
        emit("stage", "iso")
        isobuild.build_iso(args.template, work, args.name, disk.model, disk.size, items, wim_dir, partial)
        if args.sha256:
            emit("stage", "sha256")
            h = hashlib.sha256()
            with open(partial, "rb") as f:
                for blk in iter(lambda: f.read(8 << 20), b""):
                    h.update(blk)
            emit("sha", h.hexdigest())
            Path(str(out) + ".sha256").write_text(f"{h.hexdigest()} *{out.name}\n")
        os.replace(partial, out)
        ok = True
    finally:
        if not ok:
            partial.unlink(missing_ok=True)
        if not args.keep_work:
            shutil.rmtree(work, ignore_errors=True)
            if base:
                try:
                    base.rmdir()  # hanya bila kosong
                except OSError:
                    pass
    if args.owner is not None:
        os.chown(out, args.owner, -1)
    emit("done", str(out))


def _emitter(machine):
    def emit(kind, text):
        print(f"@{kind} {text}" if machine else text, flush=True)
    return emit


def main(argv=None):
    ap = argparse.ArgumentParser(prog="geassiso")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("disks").set_defaults(fn=cmd_disks)
    d = sub.add_parser("detect")
    d.add_argument("--disk")
    d.add_argument("--disk-json")
    d.set_defaults(fn=cmd_detect)
    b = sub.add_parser("build")
    b.add_argument("--disk")
    b.add_argument("--disk-json", help="fixture disk (untuk uji), pengganti --disk")
    b.add_argument("--parts", default="", help="nomor partisi data, pisah koma. EFI/MSR/Recovery otomatis")
    b.add_argument("--template", required=True, help="folder media atau ISO Windows resmi")
    b.add_argument("--out", required=True)
    b.add_argument("--name", default="Geass-ISO")
    b.add_argument("--work")
    b.add_argument("--compress", default="LZX", choices=["LZX", "XPRESS", "none"])
    b.add_argument("--dry-run", action="store_true")
    b.add_argument("--machine", action="store_true", help="keluaran @kind untuk GUI")
    b.add_argument("--sha256", action="store_true")
    b.add_argument("--keep-work", action="store_true")
    b.add_argument("--overwrite", action="store_true", help="timpa ISO keluaran yang sudah ada")
    b.add_argument("--allow-mounted", action="store_true", help="izinkan partisi sumber yang sedang terpasang")
    b.add_argument("--owner", type=int, help="uid pemilik berkas ISO")
    b.set_defaults(fn=cmd_build)
    args = ap.parse_args(argv)
    if args.cmd in ("build", "detect") and not (args.disk or args.disk_json):
        ap.error("butuh --disk atau --disk-json")
    args.fn(args)


if __name__ == "__main__":
    main()
