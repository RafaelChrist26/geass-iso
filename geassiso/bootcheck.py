"""Uji boot ISO di QEMU + OVMF. Lulus bila jendela restore di WinPE muncul."""
import os
import shutil
import socket
import sys
import subprocess
import tempfile
import time
from pathlib import Path

from . import tools

OVMF_CODE = [r"C:\\Program Files\\qemu\\share\\edk2-x86_64-code.fd", "/usr/local/share/qemu/edk2-x86_64-code.fd",
             "/opt/homebrew/share/qemu/edk2-x86_64-code.fd", "/usr/share/edk2/x64/OVMF_CODE.4m.fd", "/usr/share/edk2/ovmf/OVMF_CODE.fd",
             "/usr/share/OVMF/OVMF_CODE.fd", "/usr/share/qemu/edk2-x86_64-code.fd"]
OVMF_VARS = [r"C:\\Program Files\\qemu\\share\\edk2-i386-vars.fd", "/usr/local/share/qemu/edk2-i386-vars.fd",
             "/opt/homebrew/share/qemu/edk2-i386-vars.fd", "/usr/share/edk2/x64/OVMF_VARS.4m.fd", "/usr/share/edk2/ovmf/OVMF_VARS.fd",
             "/usr/share/OVMF/OVMF_VARS.fd"]
MARKER = "GEASSISO-READY"


def _first(paths):
    return next((p for p in paths if os.path.exists(p)), None)


def available():
    return bool(tools.find("qemu-system-x86_64") and _first(OVMF_CODE) and _first(OVMF_VARS))


def probe_image(dest):
    """Salin disk uji 4 MiB (MBR + satu partisi FAT12 berisi GEASSPROBE.TXT) ke dest. Windows hanya memasang disk tetap yang punya tabel partisi."""
    import gzip
    src = Path(__file__).resolve().parent / "assets" / "probe.img.gz"
    if hasattr(sys, "_MEIPASS"):
        src = Path(sys._MEIPASS) / "geassiso" / "assets" / "probe.img.gz"
    Path(dest).write_bytes(gzip.decompress(src.read_bytes()))


def read_probe_ready(img):
    """Baca READY.TXT di direktori akar image FAT12/16. Kembalikan teks atau ''."""
    d = Path(img).read_bytes()
    if d[510:512] == b"\x55\xaa" and d[446 + 4] != 0:  # MBR: volume FAT ada di partisi pertama
        d = d[int.from_bytes(d[446 + 8:446 + 12], "little") * 512:]
    bps = int.from_bytes(d[11:13], "little")
    spc, rsv, nfat = d[13], int.from_bytes(d[14:16], "little"), d[16]
    rootn, fatsz = int.from_bytes(d[17:19], "little"), int.from_bytes(d[22:24], "little")
    root = (rsv + nfat * fatsz) * bps
    data0 = root + ((rootn * 32 + bps - 1) // bps) * bps
    for off in range(root, root + rootn * 32, 32):
        e = d[off:off + 32]
        if e[0] == 0:
            break
        if e[:11] == b"READY   TXT" and e[0] != 0xE5:
            cl = int.from_bytes(e[26:28], "little")
            size = int.from_bytes(e[28:32], "little")
            start = data0 + (cl - 2) * spc * bps
            return d[start:start + size].decode("ascii", "ignore")
    return ""


def run(iso, shot_path, timeout=150, ram_mb=4096, on_wait=None):
    """Boot ISO, ambil tangkapan layar ke shot_path (.ppm). Mengembalikan (lulus, detik)."""
    kvm = os.access("/dev/kvm", os.W_OK)
    timeout = timeout if kvm else timeout * 4
    tmp = Path(tempfile.mkdtemp(prefix="geassiso-qemu-"))
    vars_ = tmp / "vars.fd"
    shutil.copyfile(_first(OVMF_VARS), vars_)
    probe = tmp / "probe.img"
    probe_image(probe)
    with socket.socket() as sock:  # port bebas; TCP jalan di semua sistem, soket unix tidak
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    cmd = [tools.find("qemu-system-x86_64"), "-m", str(ram_mb), "-machine", "q35", "-display", "none",
           "-monitor", f"tcp:127.0.0.1:{port},server,nowait",
           "-drive", f"if=pflash,format=raw,readonly=on,file={_first(OVMF_CODE)}",
           "-drive", f"if=pflash,format=raw,file={vars_}",
           "-device", "ich9-ahci,id=ahci",
           "-drive", f"file={iso},media=cdrom,readonly=on,if=none,id=cd",
           "-device", "ide-cd,drive=cd,bus=ahci.0",
           "-drive", f"file={probe},format=raw,if=none,id=pr", "-device", "ide-hd,drive=pr,bus=ahci.1"]
    if kvm:
        cmd[1:1] = ["-enable-kvm"]
    elif os.name == "nt":
        cmd[1:1] = ["-accel", "tcg"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=tools.NOWINDOW)
    ok, t0 = False, time.time()
    try:
        s = socket.socket()
        for _ in range(100):
            try:
                s.connect(("127.0.0.1", port))
                break
            except OSError:
                time.sleep(0.1)
        s.settimeout(2)
        while time.time() - t0 < timeout:
            time.sleep(5)
            if proc.poll() is not None:  # QEMU berhenti sendiri (ISO tidak bisa dibuka, dsb.)
                break
            if on_wait:
                on_wait(int(time.time() - t0))
            try:
                s.sendall(f"screendump {shot_path}\n".encode())
                time.sleep(1)
                s.recv(65536)
            except OSError:
                pass
            # Bukti utama: restore.cmd menulis READY.TXT ke disk uji setelah membaca plan.txt. Tangkapan layar hanya untuk thumbnail.
            if MARKER in read_probe_ready(probe):
                time.sleep(3)
                s.sendall(f"screendump {shot_path}\n".encode())
                time.sleep(1)
                try:
                    s.recv(65536)
                except OSError:
                    pass
                ok = True
                break
    finally:
        proc.kill()
        proc.wait()
        shutil.rmtree(tmp, ignore_errors=True)
    return ok, int(time.time() - t0)
