"""Capture partisi NTFS ke WIM dengan wimlib. Sumber hanya dibaca."""
import re
import subprocess
import sys

from . import tools

EXCLUSIONS = """[ExclusionList]
hiberfil.sys
pagefile.sys
swapfile.sys
"System Volume Information"
$Recycle.Bin
$WinREAgent
"""

_PCT = re.compile(rb"\((\d+)%\) done")


class CaptureError(RuntimeError):
    pass


def capture_partition(src_path, out_wim, name, config_path, compress="LZX", on_progress=None, on_phase=None):
    """Capture src_path (NTFS) ke out_wim. on_progress(persen:int) opsional."""
    with open(config_path, "w") as f:
        f.write(EXCLUSIONS)
    exe = tools.wimlib()
    if not exe:
        raise CaptureError("wimlib-imagex tidak ditemukan.")
    cmd = [exe, "capture", src_path, out_wim, name,
           f"--compress={compress}", f"--config={config_path}"]
    if sys.platform == "win32":
        cmd.append("--snapshot")  # VSS: volume yang sedang dipakai direkam dari snapshot konsisten
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0,
                            creationflags=tools.NOWINDOW)
    tail = b""
    buf = b""
    seen = set()
    try:
        while True:
            chunk = proc.stdout.read(256)
            if not chunk:
                break
            buf = (buf + chunk)[-512:]
            tail = (tail + chunk)[-2000:]
            if on_phase:
                for key, text in (("Scanning", "Memindai struktur berkas (tanpa persen, bisa lama)"),
                                  ("Archiving file data", "Mengarsipkan data")):
                    if key.encode() in buf and key not in seen:
                        seen.add(key)
                        on_phase(text)
            m = None
            for m in _PCT.finditer(buf):
                pass
            if m and on_progress:
                on_progress(int(m.group(1)))
        rc = proc.wait()
    finally:
        # Jika GUI menutup pipa (batal), on_progress melempar error: jangan biarkan wimlib yatim.
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    if rc != 0:
        raise CaptureError(f"wimlib-imagex gagal ({rc}) pada {src_path}:\n"
                           + tail.decode(errors="replace")[-600:])


def verify_wim(wim):
    """wimlib-imagex verify: baca seluruh WIM dan cocokkan hash. Cegah image rusak masuk ISO."""
    exe = tools.wimlib()
    r = subprocess.run([exe, "verify", wim], capture_output=True, text=True, creationflags=tools.NOWINDOW)
    if r.returncode != 0:
        raise CaptureError(f"Verifikasi {wim} gagal:\n" + (r.stdout + r.stderr)[-500:])
