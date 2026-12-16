import json
import struct

import pytest

from geassiso import cli, disks, isobuild, winver

LSBLK = {"path": "/dev/sdx", "model": "Test Disk", "serial": "S1", "size": "1000000000", "pttype": "gpt",
         "children": [
             {"type": "part", "path": "/dev/sdx1", "fstype": "vfat", "size": "104857600", "start": "2048",
              "parttype": "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "mountpoints": [None]},
             {"type": "part", "path": "/dev/sdx2", "fstype": None, "size": "16777216", "start": "206848",
              "parttype": "e3c9e316-0b5c-4db8-817d-f92df00215ae", "mountpoints": [None]},
             {"type": "part", "path": "/dev/sdx3", "fstype": "ntfs", "label": "Windows", "size": "500000000",
              "start": "239616", "parttype": "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7", "mountpoints": ["/mnt/w"]},
             {"type": "part", "path": "/dev/sdx4", "fstype": None, "size": "573000000", "start": "999000000",
              "parttype": "de94bba4-06d1-4d40-a16a-bfd50179d6ac", "mountpoints": []},
         ]}


def test_disk_parse_kinds_and_mount():
    d = disks._disk_from_lsblk(LSBLK)
    assert [p.kind for p in d.partitions] == ["efi", "msr", "data", "recovery"]
    assert d.partitions[2].mounted and not d.partitions[0].mounted
    assert {p.kind for p in d.partitions} & disks.LOCKED_KINDS == {"efi", "msr", "recovery"}


def test_select_items_blank_recovery_is_metadata_only():
    d = disks._disk_from_lsblk(LSBLK)
    items = cli.select_items(d, {3}, allow_mounted=True)
    by = {i["index"]: i for i in items}
    assert by[3]["wim"] == "p3.wim"
    assert by[4]["wim"] is None and by[1]["wim"] is None


def test_select_items_rejects_non_ntfs_data():
    d = disks._disk_from_lsblk(LSBLK)
    d.partitions[2].fs = "ext4"
    with pytest.raises(SystemExit, match="NTFS"):
        cli.select_items(d, {3}, allow_mounted=True)


def test_plan_text_format():
    d = disks._disk_from_lsblk(LSBLK)
    txt = isobuild.make_plan_text("LAB", "Test|Disk", d.size, cli.select_items(d, {3}, allow_mounted=True))
    lines = txt.strip().split("\r\n")
    assert lines[0].startswith("IMG|LAB|") and "Test|Disk" not in lines[0].split("|", 3)[3:4]
    assert lines[3].split("|")[:3] == ["PART", "3", "data"] and lines[3].endswith("|p3.wim")


def test_winver_family_and_advice():
    info = {"product": "Windows 10 Pro", "family": "Windows 11", "version": "23H2", "arch": "x64", "build": 22631, "ubr": 1}
    assert "Windows 11" in winver.advice(info) and "22631.1" in winver.advice(info)


def _hive(values):
    """Hive regf minimal berisi Microsoft\\Windows NT\\CurrentVersion dengan nilai REG_SZ/REG_DWORD."""
    out = bytearray(b"regf" + b"\0" * 4092)
    pos = [0]

    def alloc(data):
        off = pos[0]
        size = (len(data) + 4 + 7) & ~7
        out.extend(struct.pack("<i", -size) + data + b"\0" * (size - 4 - len(data)))
        pos[0] += size
        return off

    def nk(name, subs=(), vals=()):
        nb = name.encode("latin-1")
        lst = 0xFFFFFFFF
        if subs:
            lst = alloc(b"lf" + struct.pack("<H", len(subs)) + b"".join(struct.pack("<II", s, 0) for s in subs))
        vl = 0xFFFFFFFF
        if vals:
            vl = alloc(b"".join(struct.pack("<I", v) for v in vals))
        d = bytearray(b"nk" + struct.pack("<H", 0x20) + b"\0" * (0x4C - 4) + nb)
        struct.pack_into("<II", d, 0x14, len(subs), 0)
        struct.pack_into("<I", d, 0x1C, lst)
        struct.pack_into("<II", d, 0x24, len(vals), 0)
        struct.pack_into("<I", d, 0x28, vl)
        struct.pack_into("<H", d, 0x48, len(nb))
        return alloc(bytes(d))

    def vk(name, ty, raw):
        nb = name.encode("latin-1")
        data_off = alloc(raw)
        d = bytearray(b"vk" + struct.pack("<HIIIH", len(nb), len(raw), data_off, ty, 1) + b"\0\0" + nb)
        return alloc(bytes(d))

    vks = []
    for k, v in values.items():
        vks.append(vk(k, 4, struct.pack("<I", v)) if isinstance(v, int) else vk(k, 1, v.encode("utf-16le") + b"\0\0"))
    cv = nk("CurrentVersion", vals=vks)
    nt = nk("Windows NT", subs=[cv])
    ms = nk("Microsoft", subs=[nt])
    root = nk("ROOT", subs=[ms])
    struct.pack_into("<I", out, 0x24, root)
    return bytes(out)


def test_hive_reader_reads_build_and_product():
    h = winver.Hive(_hive({"ProductName": "Windows 10 Pro", "CurrentBuild": "19045", "UBR": 4648, "DisplayVersion": "22H2"}))
    key = h.find(winver.KEY)
    assert key is not None
    v = h.values(key)
    assert v["ProductName"] == "Windows 10 Pro" and v["CurrentBuild"] == "19045" and v["UBR"] == 4648


def test_template_check_lists_missing(tmp_path):
    with pytest.raises(RuntimeError, match="bootmgr.efi"):
        isobuild.check_template(tmp_path)


def test_windows_disk_parse_multi_partition():
    raw = json.dumps([{
        "Number": 0, "Model": "Samsung SSD", "Serial": "X1 ", "Size": 2_000_000_000_000, "Style": "GPT",
        "Partitions": [
            {"Number": 3, "GptType": "{EBD0A0A2-B9E5-4433-87C0-68B6B72699C7}", "Size": 500_000_000_000, "Offset": 300_000_000,
             "Letter": "C", "FS": "NTFS", "Label": "Windows", "Remaining": 200_000_000_000, "VolumeId": "", "Guid": "a"},
            {"Number": 1, "GptType": "{C12A7328-F81F-11D2-BA4B-00A0C93EC93B}", "Size": 100_000_000, "Offset": 1_048_576,
             "Letter": "", "FS": "FAT32", "Label": "", "Remaining": -1, "VolumeId": "", "Guid": "b"},
            {"Number": 4, "GptType": "{EBD0A0A2-B9E5-4433-87C0-68B6B72699C7}", "Size": 800_000_000_000, "Offset": 600_000_000_000,
             "Letter": "", "FS": "NTFS", "Label": "Data", "Remaining": 100, "VolumeId": "\\\\?\\Volume{abc}\\", "Guid": "c"},
        ]}, {"Number": 1, "Model": "USB MBR", "Serial": "", "Size": 8, "Style": "MBR", "Partitions": []}])
    ds = disks.parse_windows(raw)
    assert len(ds) == 1 and ds[0].path == "\\\\.\\PhysicalDrive0"
    ps = ds[0].partitions
    assert [p.kind for p in ps] == ["efi", "data", "data"]
    assert ps[1].path == "C:\\" and ps[1].used == 300_000_000_000 and ps[1].fs == "ntfs"
    assert ps[2].path == "\\\\?\\Volume{abc}\\"


def test_windows_disk_parse_single_object_and_empty():
    one = {"Number": 0, "Model": "M", "Serial": None, "Size": 1, "Style": "GPT", "Partitions": None}
    assert disks.parse_windows(json.dumps(one))[0].partitions == []
    assert disks.parse_windows("[]") == [] and disks.parse_windows("null") == []


def test_windows_partition_without_letter_uses_volume_id():
    """Laporan nyata: PowerShell memberi DriveLetter kosong sebagai NUL."""
    raw = json.dumps([{"Number": 0, "Model": "M", "Serial": "", "Size": 1, "Style": "GPT", "Partitions": [
        {"Number": 4, "GptType": "{de94bba4-06d1-4d40-a16a-bfd50179d6ac}", "Size": 1016070144, "Offset": 255041994752,
         "Letter": "\u0000", "FS": "NTFS", "Label": "", "Remaining": 60567552, "VolumeId": "\\\\?\\Volume{6e0b}\\", "Guid": "g"}]}])
    p = disks.parse_windows(raw)[0].partitions[0]
    assert p.kind == "recovery" and p.fs == "ntfs" and p.path == "\\\\?\\Volume{6e0b}\\"
    assert p.used == 1016070144 - 60567552


def _probe_ready_roundtrip():
    from geassiso import bootcheck
    import tempfile, os
    d = tempfile.mkdtemp()
    img = os.path.join(d, "p.img")
    bootcheck.probe_image(img)
    return bootcheck, img


def test_probe_image_starts_without_ready_marker():
    """QA P1-02: uji boot hanya lulus bila skrip restore menulis READY.TXT. Gambar kosong tidak lulus."""
    bootcheck, img = _probe_ready_roundtrip()
    assert bootcheck.read_probe_ready(img) == ""
    assert bootcheck.MARKER not in bootcheck.read_probe_ready(img)


def test_restore_script_uses_real_partition_numbers_and_preflight():
    """QA P0-02/P0-03: nomor partisi asli dari plan, bukan urutan daftar, dan pemeriksaan sebelum menulis."""
    from pathlib import Path
    s = (Path(__file__).resolve().parent.parent / "geassiso" / "assets" / "restore.cmd").read_text()
    assert 'set "PN_!N!=%%b"' in s
    assert "select partition %%i" not in s and "select partition %1" not in s
    for needle in (":pre", "Get-WimInfo", "terlalu kecil", "berjenis", "Huruf drive kosong", "MEDIAOK"):
        assert needle in s
    assert s.index(":pre") < s.index("clean")  # semua pemeriksaan sebelum penghapusan
