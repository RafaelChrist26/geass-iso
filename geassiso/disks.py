"""Pemindaian disk (hanya baca): lsblk di Linux, PowerShell Get-Disk di Windows."""
import json
import subprocess
import sys

from . import tools
from dataclasses import dataclass, field

GPT_KINDS = {
    "c12a7328-f81f-11d2-ba4b-00a0c93ec93b": "efi",
    "e3c9e316-0b5c-4db8-817d-f92df00215ae": "msr",
    "de94bba4-06d1-4d40-a16a-bfd50179d6ac": "recovery",
    "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7": "data",
}
# Partisi sistem: otomatis ikut, tidak bisa dicentang.
LOCKED_KINDS = {"efi", "msr", "recovery"}


@dataclass
class Partition:
    index: int
    path: str
    kind: str
    fs: str
    label: str
    size: int
    start: int
    guid: str = ""
    mounted: bool = False
    used: int = None  # byte terpakai bila sistem operasi sudah tahu (Windows)


@dataclass
class Disk:
    path: str
    model: str
    serial: str
    size: int
    pttype: str
    partitions: list = field(default_factory=list)


def _disk_from_lsblk(node):
    disk = Disk(
        path=node["path"],
        model=(node.get("model") or "").strip(),
        serial=(node.get("serial") or "").strip(),
        size=int(node["size"]),
        pttype=node.get("pttype") or "",
    )
    for i, ch in enumerate(node.get("children") or [], start=1):
        if ch.get("type") != "part":
            continue
        kind = GPT_KINDS.get((ch.get("parttype") or "").lower(), "other")
        mounts = [m for m in (ch.get("mountpoints") or []) if m]
        disk.partitions.append(Partition(
            index=i,
            path=ch["path"],
            kind=kind,
            fs=ch.get("fstype") or "",
            label=ch.get("label") or "",
            size=int(ch["size"]),
            start=int(ch.get("start") or 0),
            guid=ch.get("partuuid") or "",
            mounted=bool(mounts),
        ))
    return disk


def list_disks():
    """Semua disk fisik dengan tabel partisi GPT. Tidak menulis apa pun."""
    if sys.platform == "win32":
        return _list_windows()
    return _list_linux()


def _list_linux():
    out = subprocess.run(
        ["lsblk", "-J", "-b", "-p", "-o",
         "NAME,PATH,SIZE,MODEL,SERIAL,PTTYPE,TYPE,FSTYPE,LABEL,PARTTYPE,PARTUUID,START,MOUNTPOINTS"],
        capture_output=True, text=True, check=True).stdout
    disks = []
    for node in json.loads(out)["blockdevices"]:
        if node.get("type") == "disk" and node.get("pttype") == "gpt":
            disks.append(_disk_from_lsblk(node))
    return disks


# ---------- Windows
PS_LIST = r"""
$ErrorActionPreference='Stop'
$r = foreach ($d in Get-Disk) {
  $parts = foreach ($p in (Get-Partition -DiskNumber $d.Number -ErrorAction SilentlyContinue)) {
    $v = $null
    try { $v = $p | Get-Volume -ErrorAction Stop } catch {}
    [pscustomobject]@{
      Number=[int]$p.PartitionNumber; GptType=[string]$p.GptType; Size=[int64]$p.Size; Offset=[int64]$p.Offset
      Letter=[string]$p.DriveLetter; FS=[string]$v.FileSystem; Label=[string]$v.FileSystemLabel
      Remaining=$(if ($v) { [int64]$v.SizeRemaining } else { -1 }); VolumeId=[string]$v.UniqueId; Guid=[string]$p.Guid
    }
  }
  [pscustomobject]@{ Number=[int]$d.Number; Model=[string]$d.FriendlyName; Serial=([string]$d.SerialNumber).Trim()
    Size=[int64]$d.Size; Style=[string]$d.PartitionStyle; Partitions=@($parts) }
}
ConvertTo-Json -InputObject @($r) -Depth 5 -Compress
"""


def _as_list(x):
    """ConvertTo-Json meruntuhkan array satu elemen menjadi objek, dan array kosong menjadi null."""
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def parse_windows(raw):
    """JSON keluaran PS_LIST -> [Disk]. Hanya disk GPT."""
    data = _as_list(json.loads(raw) if isinstance(raw, str) else raw)
    disks = []
    for n in data:
        if str(n.get("Style", "")).upper() != "GPT":
            continue
        disk = Disk(path=f"\\\\.\\PhysicalDrive{n['Number']}", model=(n.get("Model") or "").strip(),
                    serial=(n.get("Serial") or "").strip(), size=int(n["Size"]), pttype="gpt")
        for i, p in enumerate(sorted(_as_list(n.get("Partitions")), key=lambda x: x.get("Offset", 0)), start=1):
            gt = (p.get("GptType") or "").strip("{}").lower()
            kind = GPT_KINDS.get(gt, "other")
            # DriveLetter kosong datang dari PowerShell sebagai karakter NUL (\u0000), bukan string kosong.
            letter = next((c for c in (p.get("Letter") or "") if c.isascii() and c.isalpha()), "")
            vol = p.get("VolumeId") or ""
            path = f"{letter}:\\" if letter else vol
            size = int(p["Size"])
            rem = p.get("Remaining", -1)
            disk.partitions.append(Partition(
                index=int(p.get("Number") or i), path=path, kind=kind, fs=(p.get("FS") or "").lower(),
                label=p.get("Label") or "", size=size, start=int(p.get("Offset", 0)) // 512,
                guid=p.get("Guid") or "", mounted=False,
                used=(size - int(rem)) if rem is not None and int(rem) >= 0 else None))
        disks.append(disk)
    return disks


def _list_windows():
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", PS_LIST],
                       capture_output=True, text=True, timeout=120, creationflags=tools.NOWINDOW)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "Get-Disk gagal")
    return parse_windows(r.stdout.strip() or "[]")
