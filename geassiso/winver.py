"""Deteksi versi Windows pada partisi NTFS, hanya baca (ntfscat + pembaca hive registri)."""
import os
import struct
import subprocess
import sys

from . import tools

HIVE = "/Windows/System32/config/SOFTWARE"
KEY = ["Microsoft", "Windows NT", "CurrentVersion"]


class Hive:
    """Pembaca regf minimal: cari kunci dan nilai REG_SZ/REG_DWORD."""

    def __init__(self, data):
        if data[:4] != b"regf":
            raise ValueError("bukan hive registri")
        self.d = data
        self.root = struct.unpack_from("<I", data, 0x24)[0]

    def cell(self, off):
        return 0x1000 + off + 4

    def key_name(self, off):
        c = self.cell(off)
        flags, = struct.unpack_from("<H", self.d, c + 2)
        n, = struct.unpack_from("<H", self.d, c + 0x48)
        raw = self.d[c + 0x4C:c + 0x4C + n]
        return raw.decode("latin-1" if flags & 0x20 else "utf-16le")

    def subkeys(self, off):
        c = self.cell(off)
        count, lst = struct.unpack_from("<II", self.d, c + 0x14)[0], struct.unpack_from("<I", self.d, c + 0x1C)[0]
        if not count or lst == 0xFFFFFFFF:
            return []
        return list(self._list(lst))

    def _list(self, off):
        c = self.cell(off)
        sig = self.d[c:c + 2]
        n, = struct.unpack_from("<H", self.d, c + 2)
        if sig in (b"lf", b"lh"):
            for i in range(n):
                yield struct.unpack_from("<I", self.d, c + 4 + 8 * i)[0]
        elif sig == b"li":
            for i in range(n):
                yield struct.unpack_from("<I", self.d, c + 4 + 4 * i)[0]
        elif sig == b"ri":
            for i in range(n):
                yield from self._list(struct.unpack_from("<I", self.d, c + 4 + 4 * i)[0])

    def find(self, path):
        off = self.root
        for part in path:
            for sub in self.subkeys(off):
                if self.key_name(sub).lower() == part.lower():
                    off = sub
                    break
            else:
                return None
        return off

    def values(self, off):
        c = self.cell(off)
        n, lst = struct.unpack_from("<II", self.d, c + 0x24)[0], struct.unpack_from("<I", self.d, c + 0x28)[0]
        out = {}
        if not n or lst == 0xFFFFFFFF:
            return out
        base = self.cell(lst)
        for i in range(n):
            v = self.cell(struct.unpack_from("<I", self.d, base + 4 * i)[0])
            nl, dl, do, ty, fl = struct.unpack_from("<HIIIH", self.d, v + 2)
            name = self.d[v + 0x14:v + 0x14 + nl].decode("latin-1" if fl & 1 else "utf-16le")
            if dl & 0x80000000:
                raw = struct.pack("<I", do)[:dl & 0x7FFFFFFF]
            else:
                raw = self.d[self.cell(do):self.cell(do) + dl]
            if ty in (1, 2):
                out[name] = raw.decode("utf-16le", "ignore").rstrip("\x00")
            elif ty == 4 and len(raw) >= 4:
                out[name] = struct.unpack("<I", raw[:4])[0]
        return out


def read_file(part_path, ntfs_path, limit=400 << 20):
    r = subprocess.run([tools.find("ntfscat") or "ntfscat", "-f", "-q", part_path, ntfs_path], capture_output=True, timeout=180)
    if r.returncode != 0 or not r.stdout:
        return None
    return r.stdout[:limit]


def has_dir(part_path, ntfs_dir):
    r = subprocess.run([tools.find("ntfsls") or "ntfsls", "-f", "-p", ntfs_dir, part_path], capture_output=True, timeout=60)
    return r.returncode == 0


def _values_linux(part_path):
    data = read_file(part_path, HIVE)
    if not data:
        return None
    try:
        h = Hive(data)
        key = h.find(KEY)
        return h.values(key) if key is not None else {}
    except (ValueError, struct.error):
        return None


def _values_windows(root):
    """Windows yang sedang berjalan: registri hidup (hive-nya terkunci). Volume lain: berkas hive."""
    root = root.rstrip("\\") + "\\"
    sysdrive = os.environ.get("SystemDrive", "C:").upper() + "\\"
    if root.upper() == sysdrive:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
            out = {}
            for name in ("ProductName", "EditionID", "DisplayVersion", "ReleaseId", "CurrentBuild", "CurrentBuildNumber", "UBR"):
                try:
                    out[name] = winreg.QueryValueEx(k, name)[0]
                except OSError:
                    pass
            return out
    try:
        with open(root + "Windows\\System32\\config\\SOFTWARE", "rb") as f:
            h = Hive(f.read(400 << 20))
        key = h.find(KEY)
        return h.values(key) if key is not None else {}
    except (OSError, ValueError, struct.error):
        return None


def detect(part_path):
    """Dict info Windows pada partisi, atau None bila bukan partisi Windows."""
    v = _values_windows(part_path) if sys.platform == "win32" else _values_linux(part_path)
    if not v:
        return None
    if "CurrentBuild" not in v and "CurrentBuildNumber" not in v:
        return None
    build = int(v.get("CurrentBuild") or v.get("CurrentBuildNumber"))
    return {
        "partition": part_path,
        "product": v.get("ProductName", ""),
        "edition": v.get("EditionID", ""),
        "version": v.get("DisplayVersion") or v.get("ReleaseId", ""),
        "build": build,
        "ubr": v.get("UBR"),
        # ProductName tetap "Windows 10" di banyak Windows 11. Build >= 22000 adalah Windows 11.
        "family": "Windows 11" if build >= 22000 else "Windows 10",
        "arch": "x64" if (os.path.isdir(part_path.rstrip("\\") + "\\Windows\\SysWOW64") if sys.platform == "win32" else has_dir(part_path, "/Windows/SysWOW64")) else "x86",
    }


def advice(info):
    """Teks petunjuk media Windows yang cocok."""
    prod = (info.get("product") or "").replace("Windows 10", info["family"]) or info["family"]
    ver = f" {info['version']}" if info.get("version") else ""
    build = f"{info['build']}" + (f".{info['ubr']}" if info.get("ubr") is not None else "")
    return (f"{prod}{ver} {info['arch']}, build {build}. "
            f"Pakai ISO {info['family']} {info['arch']} dengan build yang sama atau lebih baru.")
