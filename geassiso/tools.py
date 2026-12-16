"""Lokasi alat eksternal. Urutan: folder tools/ di samping aplikasi, PATH, lokasi bawaan Windows."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
# Aplikasi Windows tanpa konsol: proses anak berkonsol (powershell, wimlib) tidak boleh membuka jendela hitam.
NOWINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if WINDOWS else 0

_WIN_DEFAULTS = {
    "oscdimg": [r"C:\Program Files (x86)\Windows Kits\10\Assessment and Deployment Kit\Deployment Tools\amd64\Oscdimg\oscdimg.exe"],
    "qemu-system-x86_64": [r"C:\Program Files\qemu\qemu-system-x86_64.exe"],
    "7z": [r"C:\Program Files\7-Zip\7z.exe"],
}


def _bundle_dirs():
    dirs = []
    if getattr(sys, "frozen", False):
        dirs.append(Path(sys.executable).resolve().parent / "tools")
        if hasattr(sys, "_MEIPASS"):
            dirs.append(Path(sys._MEIPASS) / "tools")
    else:
        dirs.append(Path(__file__).resolve().parent.parent / "tools")
    return dirs


def find(name):
    """Path lengkap alat atau None."""
    exe = name + ".exe" if WINDOWS and not name.endswith(".exe") else name
    for d in _bundle_dirs():
        p = d / exe
        if p.is_file():
            return str(p)
    hit = shutil.which(name)
    if hit:
        return hit
    for p in _WIN_DEFAULTS.get(name, []) if WINDOWS else []:
        if os.path.isfile(p):
            return p
    return None


def wimlib():
    return find("wimlib-imagex")


def iso_writer():
    """(nama, path) pembuat ISO yang tersedia: oscdimg di Windows, mkisofs di Linux. Windows jatuh ke mkisofs bila ada."""
    for name in (("oscdimg", "mkisofs") if WINDOWS else ("mkisofs", "xorrisofs")):
        p = find(name)
        if p:
            return name, p
    return None, None
