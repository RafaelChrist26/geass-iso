import json
import os

import pytest

pytest.importorskip("PyQt5")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def window(tmp_path, monkeypatch):
    disk = {"path": "/dev/fixture", "model": "Fixture", "serial": "", "size": 4_000_000_000, "pttype": "gpt", "partitions": [
        {"index": 1, "path": "-", "kind": "efi", "fs": "vfat", "label": "", "size": 100_000_000, "start": 2048},
        {"index": 3, "path": "-", "kind": "data", "fs": "ntfs", "label": "Windows", "size": 300_000_000, "start": 3000}]}
    f = tmp_path / "disk.json"
    f.write_text(json.dumps(disk))
    monkeypatch.setenv("GEASSISO_DISK_JSON", str(f))
    from PyQt5.QtWidgets import QApplication
    from geassiso import gui
    gui.app = QApplication.instance() or QApplication([])
    gui.face, gui.mono = gui.app.font().family(), "Monospace"
    w = gui.Window()
    w.show()
    yield gui, w
    w.timer.stop()
    w.rt.stop()
    w.close()
    w.deleteLater()
    gui.app.processEvents()


@pytest.mark.parametrize("theme", [0, 1, 2])
def test_all_pages_render_in_every_theme_without_error(window, theme):
    gui, w = window
    w.theme = theme
    for p in range(11):
        w.showpage(p)
        gui.app.processEvents()
        w.grab()


def test_rapid_page_switching_during_fade_does_not_crash(window):
    gui, w = window
    for _ in range(3):
        for p in (0, 1, 2, 3, 1, 0):
            w.showpage(p)  # tanpa processEvents: transisi sebelumnya masih berjalan
    gui.app.processEvents()
