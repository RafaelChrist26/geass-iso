"""Uji boot ISO di QEMU + OVMF. Lulus bila jendela restore di WinPE muncul."""
import os
import shutil
import socket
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
# Latar WinPE Setup (24,0,82). Layar gagal UEFI hitam dengan logo TianoCore.
PE_BG = (24, 0, 82)


def _first(paths):
    return next((p for p in paths if os.path.exists(p)), None)


def available():
    return bool(tools.find("qemu-system-x86_64") and _first(OVMF_CODE) and _first(OVMF_VARS))


def _read_ppm(path):
    data = Path(path).read_bytes()
    parts = data.split(b"\n", 3)
    w, h = map(int, parts[1].split())
    return w, h, parts[3]


def screen_stats(ppm_path):
    """(porsi latar WinPE, porsi konsol gelap cmd (12,12,12))."""
    w, h, px = _read_ppm(ppm_path)
    step = 3 * 7
    pe = con = tot = 0
    for i in range(0, len(px) - 2, step):
        r, g, b = px[i], px[i + 1], px[i + 2]
        tot += 1
        if abs(r - PE_BG[0]) < 6 and abs(g - PE_BG[1]) < 6 and abs(b - PE_BG[2]) < 6:
            pe += 1
        elif abs(r - 12) < 5 and abs(g - 12) < 5 and abs(b - 12) < 5:
            con += 1
    return (pe / tot, con / tot) if tot else (0.0, 0.0)


def restore_screen_up(ppm_path):
    """Layar WinPE dengan jendela konsol restore (bukan Setup, bukan layar gagal UEFI)."""
    pe, con = screen_stats(ppm_path)
    return pe > 0.3 and 0.02 < con < 0.5


def console_has_text(ppm_path):
    """Konsol restore sudah menulis teks (piksel abu terang), bukan jendela kosong."""
    w, h, px = _read_ppm(ppm_path)
    n = 0
    for i in range(0, len(px) - 2, 3 * 3):
        r, g, b = px[i], px[i + 1], px[i + 2]
        if r > 150 and abs(r - g) < 10 and abs(g - b) < 10:
            n += 1
    return n > 400


def run(iso, shot_path, timeout=150, ram_mb=4096, on_wait=None):
    """Boot ISO, ambil tangkapan layar ke shot_path (.ppm). Mengembalikan (lulus, detik)."""
    kvm = os.access("/dev/kvm", os.W_OK)
    timeout = timeout if kvm else timeout * 4
    tmp = Path(tempfile.mkdtemp(prefix="geassiso-qemu-"))
    vars_ = tmp / "vars.fd"
    shutil.copyfile(_first(OVMF_VARS), vars_)
    with socket.socket() as probe:  # port bebas; TCP jalan di semua sistem, soket unix tidak
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    cmd = [tools.find("qemu-system-x86_64"), "-m", str(ram_mb), "-machine", "q35", "-display", "none",
           "-monitor", f"tcp:127.0.0.1:{port},server,nowait",
           "-drive", f"if=pflash,format=raw,readonly=on,file={_first(OVMF_CODE)}",
           "-drive", f"if=pflash,format=raw,file={vars_}",
           "-device", "ich9-ahci,id=ahci",
           "-drive", f"file={iso},media=cdrom,readonly=on,if=none,id=cd",
           "-device", "ide-cd,drive=cd,bus=ahci.0"]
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
            if on_wait:
                on_wait(int(time.time() - t0))
            s.sendall(f"screendump {shot_path}\n".encode())
            time.sleep(1)
            try:
                s.recv(65536)
            except OSError:
                pass
            if os.path.exists(shot_path) and restore_screen_up(shot_path):
                time.sleep(8)  # beri waktu skrip menulis layar pertama
                s.sendall(f"screendump {shot_path}\n".encode())
                time.sleep(1)
                try:
                    s.recv(65536)
                except OSError:
                    pass
                ok = console_has_text(shot_path)
                break
    finally:
        proc.kill()
        proc.wait()
        shutil.rmtree(tmp, ignore_errors=True)
    return ok, int(time.time() - t0)
