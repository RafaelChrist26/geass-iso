"""Merakit ISO UEFI pemulihan: media Windows + boot.wim kustom + WIM per partisi."""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import tools

ASSETS = Path(__file__).parent / "assets"
MB = 1024 * 1024

STARTNET = "@echo off\r\nwpeinit\r\ncall X:\\geassiso\\restore.cmd\r\n"
WINPESHL = "[LaunchApps]\r\nwpeinit.exe\r\ncmd.exe, /c X:\\geassiso\\restore.cmd\r\n"


def _run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=tools.NOWINDOW, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} gagal ({r.returncode}): {(r.stderr or r.stdout)[-600:]}")
    return r


_WANT = ("boot", "efi", "bootmgr", "bootmgr.efi", "sources/boot.wim")


def _copy_wanted(root, dest):
    root = Path(root)
    for rel in _WANT:
        src = root / rel
        if src.is_dir():
            shutil.copytree(src, dest / rel, dirs_exist_ok=True)
        elif src.is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)


def _extract_iso_windows(iso, dest):
    """Pasang ISO dengan Mount-DiskImage lalu salin berkas yang diperlukan."""
    ps = ("$ErrorActionPreference='Stop';"
          f"$i=Mount-DiskImage -ImagePath '{iso}' -PassThru;"
          "try{($i|Get-Volume).DriveLetter}finally{}")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                       creationflags=tools.NOWINDOW)
    letter = r.stdout.strip()
    if r.returncode != 0 or not letter:
        raise RuntimeError("Gagal memasang ISO Windows: " + (r.stderr or r.stdout).strip()[-300:])
    try:
        _copy_wanted(letter + ":\\", dest)
    finally:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        f"Dismount-DiskImage -ImagePath '{iso}'"], capture_output=True, creationflags=tools.NOWINDOW)


def resolve_template(template, workdir):
    """template: folder media (bootmgr, bootmgr.efi, boot/, efi/, sources/boot.wim) atau ISO Windows."""
    template = Path(template)
    if template.is_dir():
        return template
    dest = Path(workdir) / "template"
    dest.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        _extract_iso_windows(str(template), dest)
        return dest
    sevenz = tools.find("7z") or tools.find("7zz")
    if not sevenz:
        raise RuntimeError("7z tidak ditemukan. Diperlukan untuk membaca ISO Windows.")
    _run([sevenz, "x", "-y", f"-o{dest}", str(template),
          "boot", "efi", "bootmgr", "bootmgr.efi", "sources/boot.wim"])
    return dest


def check_template(tpl):
    need = ["bootmgr.efi", "boot/boot.sdi", "efi/boot/bootx64.efi",
            "efi/microsoft/boot/efisys_noprompt.bin", "efi/microsoft/boot/bcd", "sources/boot.wim"]
    missing = [n for n in need if not (Path(tpl) / n).exists()]
    if missing:
        raise RuntimeError("Media Windows tidak lengkap, hilang: " + ", ".join(missing))


def make_plan_text(name, model, size_bytes, items):
    """items: [{index, kind, label, size_bytes, fs, wim|None}] -> plan.txt untuk restore.cmd."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"IMG|{name}|{now}|{model or '-'}|{size_bytes // (1024 ** 3)} GB|gpt"]
    for it in items:
        lines.append("PART|{}|{}|{}|{}|{}|{}".format(
            it["index"], it["kind"], (it["label"] or it["kind"].upper()).replace("|", "_"),
            it["size_bytes"] // MB, it["fs"] or "-", it["wim"] or "-"))
    return "\r\n".join(lines) + "\r\n"


def prepare_boot_wim(src_boot_wim, out_boot_wim):
    shutil.copyfile(src_boot_wim, out_boot_wim)
    startnet = Path(out_boot_wim).with_suffix(".startnet.cmd")
    restore = Path(out_boot_wim).with_suffix(".restore.cmd")
    startnet.write_bytes(STARTNET.encode("ascii"))
    restore.write_bytes((ASSETS / "restore.cmd").read_text().replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii"))
    shl = Path(out_boot_wim).with_suffix(".shl.ini")
    shl.write_bytes(WINPESHL.encode("ascii"))
    # Garis miring: perintah update wimlib memperlakukan backslash sebagai escape.
    cmds = (f'add "{shl.as_posix()}" /Windows/System32/winpeshl.ini\n'
            f'add "{startnet.as_posix()}" /Windows/System32/startnet.cmd\n'
            f'add "{restore.as_posix()}" /geassiso/restore.cmd\n')
    # Indeks 2 = image Setup (boot index bawaan media). SYSTEMROOT indeks 1 tidak cocok untuk boot langsung.
    _run([tools.wimlib() or "wimlib-imagex", "update", str(out_boot_wim), "2"], input=cmds)
    startnet.unlink()
    restore.unlink()
    shl.unlink()


def build_iso(template, workdir, name, model, size_bytes, items, wim_dir, out_iso, label="GEASSISO"):
    """items sudah berisi nama file wim (relatif ke wim_dir). Mengembalikan path ISO."""
    work = Path(workdir)
    tpl = resolve_template(template, work)
    check_template(tpl)
    tree = work / "tree"
    if tree.exists():
        shutil.rmtree(tree)
    (tree / "sources").mkdir(parents=True)
    (tree / "geassiso").mkdir()
    shutil.copy2(tpl / "bootmgr.efi", tree / "bootmgr.efi")
    if (tpl / "bootmgr").exists():
        shutil.copy2(tpl / "bootmgr", tree / "bootmgr")
    for d in ("boot", "efi"):
        shutil.copytree(tpl / d, tree / d)
    prepare_boot_wim(tpl / "sources" / "boot.wim", tree / "sources" / "boot.wim")
    (tree / "geassiso" / "plan.txt").write_bytes(make_plan_text(name, model, size_bytes, items).encode("ascii", "replace"))
    (tree / "geassiso" / "layout.json").write_text(json.dumps(
        {"name": name, "model": model, "size_bytes": size_bytes, "partitions": items}, indent=2))
    for it in items:
        if it["wim"]:
            _place(Path(wim_dir).resolve() / it["wim"], tree / "geassiso" / it["wim"])
    _write_iso(tree, out_iso, label)
    return Path(out_iso)


def _place(src, dst):
    """WIM besar tidak disalin. Linux: symlink. Windows: pindah (volume sama), karena oscdimg tidak mengikuti symlink."""
    if sys.platform == "win32":
        os.replace(src, dst)
    else:
        dst.symlink_to(src)


def _write_iso(tree, out_iso, label):
    name, exe = tools.iso_writer()
    efi = Path(tree) / "efi" / "microsoft" / "boot" / "efisys_noprompt.bin"
    if name == "oscdimg":
        # -m: abaikan batas ukuran, -u2 -udfver102: UDF murni (install.wim > 4 GB), boot UEFI dari efisys_noprompt.bin
        _run([exe, "-m", "-u2", "-udfver102", f"-l{label}", f"-bootdata:1#pEF,e,b{efi}", str(tree), str(out_iso)])
    elif name:
        _run([exe, "-f", "-iso-level", "3", "-udf", "-D", "-N", "-joliet-long", "-relaxed-filenames",
              "-V", label, "-eltorito-platform", "efi", "-b", "efi/microsoft/boot/efisys_noprompt.bin",
              "-no-emul-boot", "-o", str(out_iso), str(tree)])
    else:
        raise RuntimeError("Pembuat ISO tidak ditemukan (oscdimg atau mkisofs).")
