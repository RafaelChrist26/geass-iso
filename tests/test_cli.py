import json
from pathlib import Path

import pytest

from geassiso import cli, tools

needs_wimlib = pytest.mark.skipif(not tools.wimlib(), reason="wimlib-imagex tidak ada")


def _disk_json(tmp_path, mounted=False, data=True):
    parts = [{"index": 1, "path": "-", "kind": "efi", "fs": "vfat", "label": "", "size": 100_000_000, "start": 2048},
             {"index": 2, "path": "-", "kind": "msr", "fs": "", "label": "", "size": 16_000_000, "start": 3000}]
    if data:
        parts.append({"index": 3, "path": str(tmp_path / "missing.img"), "kind": "data", "fs": "ntfs", "label": "Windows",
                      "size": 300_000_000, "start": 4000, "mounted": mounted})
    f = tmp_path / "disk.json"
    f.write_text(json.dumps({"path": "/dev/fixture", "model": "Fixture", "serial": "", "size": 4_000_000_000,
                             "pttype": "gpt", "partitions": parts}))
    return str(f)


def _run(tmp_path, *extra, disk=None, out=None):
    out = out or tmp_path / "hasil.iso"
    argv = ["build", "--disk-json", disk or _disk_json(tmp_path), "--parts", "3", "--template", str(tmp_path / "tpl"),
            "--out", str(out), "--work", str(tmp_path / "work"), *extra]
    cli.main(argv)


def test_existing_iso_survives_a_failed_build(tmp_path):
    """QA P0-01: build gagal tidak boleh menghapus ISO lama atau berkas lain di folder kerja."""
    (tmp_path / "tpl").mkdir()  # template tidak lengkap
    out = tmp_path / "hasil.iso"
    out.write_bytes(b"ISO LAMA")
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "wims").mkdir()
    (tmp_path / "work" / "wims" / "milik-pengguna.txt").write_text("jangan hapus")
    with pytest.raises(SystemExit):
        _run(tmp_path, "--overwrite")
    assert out.read_bytes() == b"ISO LAMA"
    assert (tmp_path / "work" / "wims" / "milik-pengguna.txt").read_text() == "jangan hapus"


def test_existing_output_is_refused_without_overwrite(tmp_path):
    (tmp_path / "tpl").mkdir()
    out = tmp_path / "hasil.iso"
    out.write_bytes(b"ISO LAMA")
    with pytest.raises(SystemExit, match="sudah ada"):
        _run(tmp_path)
    assert out.read_bytes() == b"ISO LAMA"


def test_build_without_data_partition_fails(tmp_path):
    """QA P1-01: ISO tanpa partisi data Windows bukan keberhasilan."""
    (tmp_path / "tpl").mkdir()
    with pytest.raises(SystemExit, match="partisi data"):
        cli.main(["build", "--disk-json", _disk_json(tmp_path, data=False), "--parts", "", "--template", str(tmp_path / "tpl"),
                  "--out", str(tmp_path / "x.iso"), "--dry-run"])


def test_mounted_partition_is_refused_like_the_gui(tmp_path):
    """QA P1-03: CLI menolak partisi terpasang, sama seperti GUI."""
    (tmp_path / "tpl").mkdir()
    with pytest.raises(SystemExit, match="terpasang"):
        _run(tmp_path, disk=_disk_json(tmp_path, mounted=True))


def test_mounted_partition_allowed_with_flag(tmp_path):
    from geassiso import disks
    d = disks.Disk("/dev/x", "m", "", 1, "gpt", [disks.Partition(3, "p", "data", "ntfs", "W", 1, 0, mounted=True)])
    assert cli.select_items(d, {3}, allow_mounted=True)[0]["wim"] == "p3.wim"


def test_incomplete_template_fails_before_capture(tmp_path):
    (tmp_path / "tpl").mkdir()
    with pytest.raises(SystemExit, match="bootmgr.efi"):
        _run(tmp_path)
    assert not (tmp_path / "work").exists() or not list((tmp_path / "work").iterdir())
