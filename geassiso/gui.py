#!/usr/bin/env python3
"""GUI Geass-ISO, tersambung ke mesin (geassiso.*). Disk sumber hanya dibaca.
Tampilan berasal dari prototipe Builder-Desktop/Builder.py."""
import json
import ntpath
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt5.QtCore import *
from PyQt5.QtGui import *
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import *

from . import __version__, bootcheck, disks as dsk, isobuild, tools, winver

try:
    import darkdetect
except ImportError:
    darkdetect = None

app = None
face = mono = ''
ASSETS = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / ('geassiso/assets' if hasattr(sys, '_MEIPASS') else 'assets')
LOGO = str(ASSETS / 'Geass-ISO.svg')
LINUX = sys.platform.startswith('linux')
WINDOWS = sys.platform == 'win32'
SUPPORTED = LINUX or WINDOWS


def logo(n):
    w = QLabel()
    canvas = QPixmap(n * 2, n * 2)
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(LOGO).render(p)
    p.end()
    canvas.setDevicePixelRatio(2)
    w.setPixmap(canvas)
    return w


def system_dark():
    if darkdetect:
        try:
            value = darkdetect.theme()
            if value in ('Light', 'Dark'):
                return value == 'Dark'
        except Exception:
            pass
    return app.palette().window().color().lightness() < 128


names = ['Pilih disk sumber', 'Pilih partisi', 'Opsi pembuatan ISO', 'Ringkasan', 'Progres pembuatan ISO', 'Hasil pembuatan ISO', 'Disk tidak ditemukan', 'Perekaman gagal', 'Konfirmasi pembatalan', 'Hak akses administrator', 'Uji boot gagal']
steps=['Disk sumber','Partisi','Opsi','Ringkasan','Progres','Hasil']
icons={'disk':'M3 13L6 4H18L21 13V20H3ZM3 13H21M6 16.5H8M11 16.5H12','lock':'M5 10H19V21H5ZM8 10V7A4 4 0 0 1 16 7V10M12 15V16','check':'M5 12L10 17L20 6','arrow':'M4 12H20M14 6L20 12L14 18','back':'M20 12H4M10 6L4 12L10 18','info':'M22 12A10 10 0 1 0 2 12A10 10 0 1 0 22 12M12 11V16M12 7V7.2','warn':'M12 3L22 20H2ZM12 9V13M12 16V16.2','copy':'M8 8H20V21H8ZM15 5V3H4V16H5','refresh':'M20 10A8 8 0 1 0 19 16M20 4V10H14','usb':'M12 18V3M9 6L12 3L15 6M12 14L6 10V8M12 16L18 12V9M10 20A2 2 0 1 0 14 20A2 2 0 1 0 10 20','folder':'M2 6H10L12 8H22V20H2ZM2 9H22','iso':'M21 12A9 9 0 1 0 3 12A9 9 0 0 0 21 12M15 12A3 3 0 1 1 9 12A3 3 0 0 1 15 12M12 6L8 8M16 16L12 18','shield':'M12 2L21 6V11Q21 18 12 22Q3 18 3 11V6ZM8 12L11 15L16 9'}
def icon(key,col=None,n=18):
    pix=QPixmap(n,n);pix.fill(Qt.transparent);p=QPainter(pix)
    QSvgRenderer(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{icons[key]}" fill="none" stroke="{col or ink}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'.encode()).render(p);p.end();return pix
def pic(*a):
    w=QLabel();w.setPixmap(icon(*a));return w
def label(t,col=None,n=13,b=False):
    w=QLabel(t);w.setTextFormat(Qt.PlainText);w.setStyleSheet(f'color:{col or ink};font-size:{n}px;font-weight:{600 if b else 400};');return w
def frame(bg,r=0,edge=None):
    w=QFrame();w.setObjectName('panel');w.setStyleSheet(f'QFrame#panel{{background:{bg};border-radius:{r}px;border:{("1px solid "+edge) if edge else "none"};}}');return w
def layout(w,vert=False,m=0,g=8):
    l=(QVBoxLayout if vert else QHBoxLayout)(w);l.setSpacing(g);l.setContentsMargins(*((m,)*4 if isinstance(m,int) else m));return l
def add(l,*items):
    for item in items:
        if item is None:continue
        if type(item)==int:l.addStretch(item)
        elif type(item)==tuple:l.addWidget(*item)
        else:l.addWidget(item)
def row(*items,m=0,g=8,bg='transparent',r=0,edge=None,v=False):
    w=frame(bg,r,edge);add(layout(w,v,m,g),*items);return w
def fix(w,x=0,y=0):
    if x:w.setFixedWidth(x)
    if y:w.setFixedHeight(y)
    return w
def btn(t,fn=None,k='',style=''):
    w=QPushButton(t);w.setObjectName(style);w.setFixedHeight(34)
    if k:w.setIcon(QIcon(icon(k,'white' if style else ink,16)))
    if fn is None:w.setEnabled(False)
    else:w.clicked.connect(lambda _:fn())
    return w
def line():return fix(frame(edge),y=1)
def badge():return fix(row(pic('lock',blue,15),label('Hanya dibaca',blue,12,True),m=(10,0,10,0),bg=soft,r=5,g=6),y=28)
def notice(t,warning=False):
    c=gold if warning else blue
    a=label(t,c,12);a.setWordWrap(True)
    return row(pic('warn' if warning else 'info',c), (a,1),bg=amber if warning else soft,r=5,m=(12,9,12,9))
def bar(x):
    w=QProgressBar();w.setValue(x);w.setTextVisible(False);w.setFixedHeight(7);return w
def fmt(x):return ('%.2f'%x).rstrip('0').rstrip('.').replace('.',',')
def size(x):return fmt(x/1000)+' GB' if x>=1000 else str(x)+' MB'
class Mark(QCheckBox):
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        y=(self.height()-16)//2
        c=QColor('#1866cd' if self.isEnabled() else muted)
        p.setPen(QPen(c if self.isChecked() or self.hasFocus() else QColor(muted),1.25))
        p.setBrush(c if self.isChecked() else QColor(bg))
        p.drawRoundedRect(QRectF(1,y+1,14,14),3,3)
        if self.isChecked():p.drawPixmap(1,y+1,icon('check','white' if c.lightness()<160 else '#172232',14))
        if self.text():
            p.setPen(QColor(ink));p.drawText(self.rect().adjusted(22,0,0,0),Qt.AlignVCenter,self.text())
        p.end()


LOCKED = dsk.LOCKED_KINDS
RATIO = [0.6, 0.69, 1.0]
CODECS = ['LZX', 'XPRESS', 'none']
CODEC_NAMES = ['LZX', 'XPRESS', 'Tanpa kompresi']
STEP_OF = [0, 1, 2, 3, 4, 5, 0, 4, 4, 0, 5]
ROOT = str(Path(__file__).resolve().parent.parent)


def sz(b):
    return size(int(b // 1_000_000))


def mmss(s):
    s = int(s)
    return '%02d:%02d' % (s // 60, s % 60)


class Boot(QThread):
    result = pyqtSignal(str, str, int)

    def __init__(self, iso):
        super().__init__()
        self.iso = iso
        self.shot = os.path.join(tempfile.mkdtemp(prefix='geassiso-shot-'), 'boot.ppm')

    def run(self):
        if not bootcheck.available():
            self.result.emit('skip', '', 0)
            return
        ok, secs = bootcheck.run(self.iso, self.shot)
        self.result.emit('pass' if ok else 'fail', self.shot if os.path.exists(self.shot) else '', secs)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Geass-ISO')
        self.resize(1100, 720)
        self.setMinimumSize(900, 600)
        self.base = layout(self, True, 0, 0)
        self.theme = 0
        self.page = 0
        self.codec = 0
        self.opts = [str(Path.home()), 'Windows-Backup.iso', '', '']
        self.dialog = None
        self.proc = None
        self.thread = None
        self.fixture = os.environ.get('GEASSISO_DISK_JSON')
        self.winvers, self.detecting = {}, False
        self.reset_run()
        self.rt = QTimer(self)
        self.rt.setSingleShot(True)
        self.rt.timeout.connect(lambda: self.showpage(4) if self.page == 4 and not self.dialog else None)
        self.isdark = system_dark()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.checktheme)
        self.timer.start(3000)
        self.scan()
        self.showpage(0 if self.disks else 6)

    # ---------- data
    def reset_run(self):
        self.running = self.canceled = False
        self.stages, self.si, self.pct = [], 0, 0
        self.logs, self.buf, self.sha, self.donepath, self.err = [], '', '', '', ''
        self.boot, self.bootshot, self.bootsecs, self.stage_t0 = '', '', 0, 0

    def scan(self):
        self.used = {}
        self.disk = 0
        try:
            if self.fixture:
                import json
                raw = json.loads(Path(self.fixture).read_text())
                parts = [dsk.Partition(**p) for p in raw.pop('partitions')]
                self.disks = [dsk.Disk(partitions=parts, **raw)]
            else:
                self.disks = [d for d in dsk.list_disks() if d.partitions]
        except Exception as e:
            self.disks = []
            self.scan_error = (str(e) if SUPPORTED else 'Sistem ini belum didukung. Perekaman tersedia di Linux dan Windows.')[:200]
        else:
            self.scan_error = ''
        self.reset_sel()

    def reset_sel(self):
        self.sel = {p.index: True for p in self.parts() if self.supported(p) and p.kind == 'data'}

    def parts(self):
        return self.disks[self.disk].partitions if self.disks else []

    def supported(self, p):
        return p.kind in LOCKED or (p.kind == 'data' and p.fs == 'ntfs')

    def chosen(self, p):
        return p.kind in LOCKED or bool(self.sel.get(p.index))

    def datasel(self):
        return [p for p in self.parts() if p.kind == 'data' and self.sel.get(p.index)]

    def pname(self, p):
        if p.kind in LOCKED:
            return {'efi': 'EFI', 'msr': 'MSR', 'recovery': 'Recovery'}[p.kind]
        return f'{p.index}: {p.label}' if p.label else f'Partisi {p.index}'

    def usedbytes(self, p):
        if p.used is not None:
            return p.used
        if p.path not in self.used:
            v = None
            if p.fs == 'ntfs' and LINUX:
                try:
                    r = subprocess.run(['ntfsresize', '-i', '-f', p.path], capture_output=True, text=True, timeout=60)
                    m = re.search(r'Space in use\s*:\s*(\d+) MB', r.stdout)
                    if m:
                        v = int(m.group(1)) * 1_000_000
                except Exception:
                    pass
            self.used[p.path] = v
        return self.used[p.path]

    def est(self, p):
        if p.kind in ('efi', 'msr') or p.fs != 'ntfs':
            return 0
        u = self.usedbytes(p)
        return int((u if u is not None else p.size * 0.5) * RATIO[self.codec])

    def sum_est(self):
        return sum(self.est(p) for p in self.parts() if self.chosen(p) and self.supported(p)) + 400_000_000

    def outpath(self):
        return (ntpath if sys.platform == 'win32' else posixpath).join(self.opts[0], self.opts[1])

    def problems(self):
        bl = []
        if not SUPPORTED:
            bl.append('Perekaman hanya didukung di Linux dan Windows.')
        if not self.datasel():
            bl.append('Pilih minimal satu partisi data.')
        if not tools.wimlib():
            bl.append('wimlib-imagex tidak ditemukan.' + (' Taruh wimlib-imagex.exe di folder tools di samping aplikasi atau di PATH.' if WINDOWS else ''))
        if not tools.iso_writer()[0]:
            bl.append('Pembuat ISO tidak ditemukan.' + (' Pasang Windows ADK (Deployment Tools) untuk oscdimg.exe.' if WINDOWS else ' Pasang genisoimage.'))
        if LINUX and not tools.find('ntfscat'):
            bl.append('ntfscat tidak ditemukan. Pasang ntfs-3g.')
        tpl = self.opts[3]
        if not tpl or not os.path.exists(tpl):
            bl.append('Media Windows belum dipilih atau tidak ditemukan.')
        elif os.path.isdir(tpl):
            try:
                isobuild.check_template(tpl)
            except RuntimeError as e:
                bl.append(str(e))
        elif not WINDOWS and not (tools.find('7z') or tools.find('7zz')):
            bl.append('7z tidak ditemukan. Diperlukan untuk membaca ISO Windows.')
        out, name = self.opts[0], self.opts[1]
        if not name.lower().endswith('.iso') or '/' in name or '\\' in name:
            bl.append('Nama ISO harus berakhiran .iso dan tanpa folder.')
        if not os.path.isdir(out):
            bl.append('Folder keluaran tidak ada.')
        else:
            need = 2 * self.sum_est()
            free = shutil.disk_usage(out).free
            if free < need:
                bl.append(f'Ruang tidak cukup. Tersedia {sz(free)}, diperlukan {sz(need)}.')
            if os.path.exists(self.outpath()):
                bl.append('Berkas ISO dengan nama itu sudah ada. Ganti nama atau hapus dulu.')
            if WINDOWS:
                drive = os.path.splitdrive(os.path.abspath(out))[0].upper()
                clash = [self.pname(q) for q in self.parts() if self.chosen(q) and q.path[:2].upper() == drive and drive]
                if clash:
                    bl.append(f'Folder keluaran berada di volume sumber {drive}. Simpan ISO di drive lain.')
        busy = [self.pname(p) for p in self.parts() if self.chosen(p) and p.mounted]
        if busy:
            bl.append('Volume sumber terpasang: ' + ', '.join(busy) + '. Lepaskan sebelum merekam.')
        return bl

    # ---------- tema
    def checktheme(self):
        if self.theme:
            return
        dark = system_dark()
        if self.isdark != dark:
            self.isdark = dark
            self.showpage(self.page)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ApplicationPaletteChange and hasattr(self, 'page') and not self.theme:
            QTimer.singleShot(0, lambda: self.showpage(self.page))

    def closeEvent(self, e):
        if self.proc and self.proc.state() != QProcess.NotRunning:
            self.proc.kill()
        super().closeEvent(e)

    # ---------- kerangka halaman
    def showpage(self, p):
        global ink, muted, edge, bg, base, rail, blue, soft, amber, gold, barbg
        if self.dialog:
            self.dialog.blockSignals(True)
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None
        prev = getattr(self, 'page', None)
        self.page = p
        dark = self.theme == 2 or (not self.theme and self.isdark)
        ink, muted, edge, bg, base, rail, blue, soft, amber, gold, barbg = ('#edf0f6', '#adb7c6', '#414852', '#21252c', '#292e36', '#272c34', '#87b8ff', '#253e5f', '#40341f', '#ffcf79', '#515d6e') if dark else ('#172232', '#566476', '#d4dae2', '#ffffff', '#f4f6f8', '#f1f4f8', '#125fc6', '#e5f0ff', '#fff4da', '#805000', '#c4cfde')
        if self.base.count():
            old = self.base.takeAt(0).widget()
            if getattr(self, '_anim', None) is not None:
                self._anim.stop()  # hentikan transisi sebelum widgetnya dibuang
                self._anim = None
            old.setGraphicsEffect(None)
            old.hide()
            old.deleteLater()
        self.root = frame(bg)
        self.base.addWidget(self.root)
        self._fade_in(prev != p)
        outer = layout(self.root, True, 0, 0)
        self.setStyleSheet(f"""
        QWidget{{font:13px '{face}';color:{ink}}}
        QMenuBar,QMenu,QDialog{{background:{base}}} QMenuBar::item{{padding:4px 10px}} QMenu::item:selected,QMenuBar::item:selected{{background:{soft}}}
        QPushButton,QLineEdit,QComboBox{{background:{base};border:1px solid {barbg};padding:0 12px;border-radius:5px}}
        QPushButton:hover,QLineEdit:focus,QComboBox:focus,QPushButton:focus{{border-color:{blue}}}
        QPushButton:disabled,QComboBox:disabled,QLineEdit:disabled{{color:{muted};background:{rail};border-color:{edge}}}
        QPushButton#primary:enabled{{color:white;background:#1866cd;border-color:#1259b8;font-weight:bold}}
        QPushButton#primary:hover{{background:#1059b6}} QPushButton#danger{{color:white;background:#b72328;border-color:#a22025}}
        QPushButton:pressed{{background:{soft};border-color:{blue}}} QPushButton#primary:pressed{{background:#0c4a96}} QPushButton#danger:pressed{{background:#8f1b1f}}
        QPushButton:hover:!pressed{{background:{soft}}} QPushButton#primary:hover:!pressed{{background:#1059b6}} QPushButton#danger:hover:!pressed{{background:#a22025}}
        QLineEdit,QComboBox,QAbstractItemView{{background:{bg};selection-background-color:#1866cd;selection-color:white}}
        QProgressBar{{border:none;background:{edge};border-radius:3px}} QProgressBar::chunk{{background:{blue};border-radius:3px}}
        QCheckBox::indicator,QRadioButton::indicator{{width:16px;height:16px}}
        QScrollArea{{border:0;background:{bg}}} QScrollBar:vertical{{width:10px;background:{base}}}QScrollBar::handle:vertical{{background:{barbg};min-height:22px;border-radius:4px}}
        """)
        menu = QMenuBar()
        menu.setNativeMenuBar(False)
        file = menu.addMenu('&Berkas')
        # Aksi menu dijalankan setelah menu tertutup. Membangun ulang UI di dalam slot menu menghancurkan menu yang sedang aktif.
        file.addAction('Pindai ulang', lambda: QTimer.singleShot(0, self.rescan))
        file.addAction('Keluar', lambda: QTimer.singleShot(0, self.close))
        views = menu.addMenu('&Tampilan')
        themes = views.addMenu('Tema')
        for i, t in enumerate(['Ikuti sistem', 'Terang', 'Gelap']):
            a = themes.addAction(t, lambda _, i=i: QTimer.singleShot(0, lambda: self.settheme(i)))
            a.setCheckable(True)
            a.setChecked(self.theme == i)
        menu.addMenu('&Bantuan').addAction('Tentang Geass-ISO', lambda: self.tell(f'Geass-ISO {__version__}\nMerekam partisi Windows ke ISO UEFI pemulihan. Disk sumber hanya dibaca.'))
        add(outer, menu, line())
        step = STEP_OF[p]
        sidebar = frame(rail)
        sidebar.setFixedWidth(196)
        side = layout(sidebar, True, (12, 24, 12, 16), 0)
        side.addWidget(row(logo(42), label('Geass-ISO', ink, 17, True), 1, m=(4, 0, 0, 18)))
        for i, t in enumerate(steps):
            c = blue if i <= step else muted
            circle = fix(frame('#1866cd' if i == step else bg, 13, blue if i < step else barbg if i > step else None), 26, 26)
            l = layout(circle)
            l.addWidget(pic('check', blue, 16) if i < step else label(str(i + 1), 'white' if i == step else muted, 12, True), 0, Qt.AlignCenter)
            w = fix(row(circle, label(t, c if i == step else ink if i < step else muted, 13, i == step), 1, m=(10, 0, 8, 0), g=10, bg=soft if i == step else 'transparent', r=6), y=44)
            if i < step and not self.running:
                w.mousePressEvent = lambda e, i=i: self.showpage(i)
                w.setCursor(Qt.PointingHandCursor)
            side.addWidget(w)
            if i < 5:
                side.addWidget(row(fix(frame(blue if i < step else barbg), 1, 10), 1, m=(23, 0, 0, 0)))
        add(side, 1, line(), row(pic('iso', muted), label('UEFI  •  x86_64', muted, 12), m=(8, 16, 0, 0)))
        right = frame(bg)
        rl = layout(right, True, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = frame(bg)
        scroll.setWidget(content)
        self.main = layout(content, True, (24, 20, 24, 16), 14)
        self.main.setSizeConstraint(QLayout.SetMinimumSize)
        title = names[step] if p in (8, 9) else names[p]
        add(self.main, row(label(title, ink, 22, True), 1, badge() if p not in (6, 9) else None))
        self.status = label('', muted, 12)
        self.total = label('', blue, 12, True)
        self.status.setText('Sumber   ' + self.disks[self.disk].path if self.disks and p not in (6, 9) else 'Menunggu perangkat')
        self.actions = [btn('Kembali', lambda: self.showpage(step - 1) if step else None), btn('Lanjut', lambda: self.showpage(step + 1), style='primary')]
        self.actions[0].setEnabled(step > 0 and not self.running)
        self.make(p)
        add(rl, (scroll, 1), line(), row(1, *self.actions, m=(24, 12, 24, 12)))
        add(outer, (row(sidebar, fix(frame(edge), 1), (right, 1), g=0), 1), line(), fix(row(self.status, 1, self.total, m=(14, 0, 16, 0), bg=base), y=30))
        if p in (8, 9):
            self.prompt(p)

    def _fade_in(self, animate):
        """Transisi halus saat pindah halaman. Tidak dijalankan pada penyegaran (progres, tema)."""
        if not animate or not self.isVisible():
            return
        fx = QGraphicsOpacityEffect(self.root)
        fx.setOpacity(0.0)
        self.root.setGraphicsEffect(fx)
        anim = QPropertyAnimation(fx, b'opacity', self.root)
        anim.setDuration(180)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        root = self.root
        def done():
            try:
                root.setGraphicsEffect(None)
            except RuntimeError:  # widget sudah dibuang
                pass
            self._anim = None
        anim.finished.connect(done)
        self._anim = anim
        anim.start()

    def settheme(self, i):
        self.theme = i
        self.isdark = system_dark()
        self.showpage(self.page)

    def tell(self, t):
        QMessageBox.information(self, 'Geass-ISO', t)

    def grid(self, heads, rows, widths, numeric=99, selected=(), height=42):
        w = frame(bg, 6, edge)
        l = layout(w, True, 1, 0)
        for j, vals in enumerate([heads] + rows):
            if j:
                add(l, line())
            a = frame(base if not j else soft if j - 1 in selected else bg)
            h = layout(a, False, (14, 0, 14, 0), 8)
            for i, (v, z) in enumerate(zip(vals, widths)):
                if isinstance(v, str):
                    v = label(v, ink if j else muted, 13 if j else 12, bool(j and i == 0))
                    if i >= numeric:
                        v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    v.setToolTip(vals[i])
                    if z <= 0:
                        v.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                if z > 0:
                    add(h, fix(v, z))
                else:
                    add(h, (v, -z))
            add(l, fix(a, y=height if j else 35))
        w.setFixedHeight(37 + len(rows) * (height + 1))
        return w

    # ---------- isi halaman
    def make(self, p):
        l = self.main
        codec = CODEC_NAMES[self.codec]
        if p in (0, 6):
            if p == 0:
                rows = []
                for i, d in enumerate(self.disks):
                    b = QRadioButton()
                    b.setChecked(i == self.disk)
                    b.clicked.connect(lambda _, i=i: self.selectdisk(i))
                    mounted = 'Ya' if any(x.mounted for x in d.partitions) else 'Tidak'
                    rows.append([row(b, pic('disk', blue if i == self.disk else muted, 20), label(d.model or d.path, b=True), 1), d.path, sz(d.size), str(len(d.partitions)), mounted])
                add(l, row(label('Pilih disk Windows yang akan direkam.', muted), 1, btn('Pindai ulang', self.rescan, 'refresh')),
                    self.grid(['Model', 'Perangkat', 'Ukuran', 'Partisi', 'Terpasang'], rows, [-1, 130, 85, 56, 85], 2, [self.disk], 58),
                    notice('Geass-ISO hanya membaca disk sumber. Tidak ada perubahan yang ditulis ke disk ini.'), 1)
                ok = bool(self.sel)
                self.total.setText(f'{len(self.disks)} disk terdeteksi' if ok else 'Disk ini tidak punya partisi NTFS yang bisa direkam')
                self.actions[-1].setEnabled(ok)
            else:
                add(l, 1, row(1, pic('disk', muted, 48), 1), row(1, label('Tidak ada disk yang terdeteksi', n=16, b=True), 1),
                    row(1, label(self.scan_error or 'Periksa sambungan disk dan driver penyimpanan. Hanya disk GPT yang didukung.', muted), 1),
                    row(1, btn('Pindai ulang', self.rescan, 'refresh'), btn('Jalankan sebagai administrator', self.elevate, 'shield') if WINDOWS and self.need_root() else None, 1), 1)
                self.actions[-1].setEnabled(False)
        if p == 1:
            d = self.disks[self.disk]
            ps = d.partitions
            l.setSpacing(12)
            add(l, row(pic('disk', blue, 22), label(d.model or d.path, n=15, b=True), label(d.path, muted), 1, label(f'{sz(d.size)}   ·   {d.pttype.upper()}', muted)))
            blocks = []
            for i, q in enumerate(ps):
                w = frame(blue if self.chosen(q) and self.supported(q) else barbg, 2)
                blocks.append((w, max(1, int(q.size / 1e9))) if q.size >= 1e9 else fix(w, 6))
            add(l, fix(row(*blocks, g=3), y=13))
            rows = []
            for q in ps:
                locked = q.kind in LOCKED
                ok = self.supported(q)
                b = Mark()
                b.setChecked(self.chosen(q) and ok)
                b.setEnabled(ok and not locked)
                b.clicked.connect(lambda v, i=q.index: self.change(i, v))
                u = self.usedbytes(q) if ok and not locked else None
                e = self.est(q) if ok else 0
                jenis = row(pic('lock', muted, 14), label('Otomatis', muted, 12), 1) if locked else (q.fs.upper() if ok else 'Tidak didukung')
                rows.append([row(b, label(self.pname(q), b=True), 1), jenis, sz(q.size), sz(u) if u else '—', ('' if u or not e else '~') + sz(e) if e else '—'])
            sel = [i for i, q in enumerate(ps) if q.kind == 'data' and self.sel.get(q.index)]
            add(l, self.grid(['Partisi', 'Jenis', 'Ukuran', 'Terpakai', 'Estimasi'], rows, [-1, 120, 95, 91, 95], 2, sel, 38),
                label('Partisi sistem disertakan otomatis. MSR disimpan sebagai metadata. EFI dibuat ulang dari metadata.', muted, 12), 1)
            n = sum(1 for q in ps if self.chosen(q) and self.supported(q))
            self.total.setText(f'{n} dari {len(ps)} partisi dipilih     •     Estimasi {codec}   {sz(self.sum_est())}')
            if not self.datasel():
                self.actions[-1].setEnabled(False)
                self.total.setText('Pilih minimal satu partisi data untuk membuat ISO.')
        if p == 2:
            def combo(opts, index, attr, enabled=True):
                c = QComboBox()
                c.addItems(opts)
                c.setCurrentIndex(index)
                c.setEnabled(enabled)
                c.currentIndexChanged.connect(lambda j: self.option(attr, j))
                return fix(c, 185, 34)

            def field(t, *a):
                return row(fix(label(t, b=True), 158), *a)

            def entry(i, enabled=True):
                e = fix(QLineEdit(self.opts[i]), y=34)
                e.setEnabled(enabled)
                e.textChanged.connect(lambda v, i=i: self.opts.__setitem__(i, v))
                return e
            add(l, field('Kompresi', combo(CODEC_NAMES, self.codec, 'codec'), 1),
                field('Ukuran ISO maks.', combo(['Tanpa batas'], 0, 'limit', False), label('Pemisahan otomatis belum tersedia.', muted, 12), 1), line())
            e0, e1, e3, e2 = entry(0), entry(1), entry(3), entry(2, False)
            add(l, field('Folder keluaran', (e0, 1), btn('Pilih…', lambda: self.pickdir(e0), 'folder')),
                field('Nama ISO', (e1, 1)),
                field('Media Windows', (e3, 1), btn('Pilih ISO…', lambda: self.pickiso(e3), 'iso')),
                field('', label('ISO Windows resmi atau folder media (bootmgr.efi, boot, efi, sources/boot.wim).', muted, 12), 1),
                self.winver_card(),
                field('Driver NVMe/RAID', (e2, 1)),
                field('', label('Penyisipan driver belum tersedia.', muted, 12), 1),
                notice('Simpan ISO di luar disk sumber. Ruang kosong yang diperlukan sekitar dua kali estimasi, karena WIM sementara dan ISO ada bersamaan.'), 1)
            self.total.setText('Estimasi ISO   ' + sz(self.sum_est()))
        if p == 3:
            d = self.disks[self.disk]
            ps = [self.pname(q) for q in self.parts() if self.chosen(q) and self.supported(q)]
            rows = [['Sumber', f'{d.model or d.path}   ·   {d.path}   ·   {d.pttype.upper()}'], ['Partisi', ', '.join(ps)],
                    ['Kompresi', codec], ['Berkas ISO', self.outpath()], ['Media Windows', self.opts[3] or '—']]
            add(l, self.grid(['Konfigurasi', 'Pilihan'], rows, [143, -1], height=35))
            bl = self.problems()
            if bl:
                add(l, notice('\n'.join(bl), True), 1)
            else:
                add(l, notice('Semua pemeriksaan lulus. Matikan Windows sepenuhnya, bukan hibernasi, sebelum merekam.'), 1)
            ok = not bl
            self.actions[1:] = [btn('Periksa ulang', lambda: self.showpage(3), 'refresh'), btn('Mulai perekaman', self.start if ok else None, style='primary' if ok else '')]
            self.total.setText('Estimasi ISO   ' + sz(self.sum_est()))
        if p in (4, 7, 8):
            err = p == 7
            rows = []
            for i, (key, t) in enumerate(self.stages):
                running = i == self.si and self.running
                x = 100 if i < self.si or (i == self.si and not self.running and not err and self.donepath) else (self.pct if running and key.startswith('capture') else 0)
                if err and i == self.si:
                    status = 'Gagal'
                elif i < self.si:
                    status = 'Selesai'
                elif i == self.si:
                    status = 'Berjalan'
                else:
                    status = 'Menunggu'
                eta = '—'
                if running and key.startswith('capture') and self.pct > 2:
                    el = __import__('time').time() - self.stage_t0
                    eta = mmss(el / self.pct * (100 - self.pct))
                rows.append([t, row((bar(x), 1), fix(label(str(x) + '%' if key.startswith('capture') or x == 100 else '', muted, 12), 38)), status, eta])
            if err:
                add(l, fix(notice(self.err or 'Proses berhenti tanpa keterangan.', True), y=70))
            log = QPlainTextEdit()
            log.setReadOnly(True)
            log.setStyleSheet(f'background:#111820;color:#dce7f6;font:12px "{mono}";border:0;border-radius:4px;padding:6px;')
            log.setMinimumHeight(72)
            log.setPlainText('\n'.join(self.logs[-300:]))
            log.moveCursor(QTextCursor.End)
            if err:
                log.setFixedHeight(76)
                l.setSpacing(8)
                l.setContentsMargins(24, 12, 24, 8)
            add(l, self.grid(['Tahap', 'Progres', 'Status', 'Sisa waktu'], rows, [166, -1, 120, 88], 3, [self.si], 28 if err else 33), label('Log proses', b=True), (log, 1))
            self.actions = [btn('Simpan log', self.savelog, 'copy'), btn('Kembali ke opsi', lambda: self.showpage(2)), btn('Coba lagi', self.start, 'refresh', 'primary')] if err else [btn('Batal', lambda: self.showpage(8))]
            if self.stages:
                self.total.setText(f'Tahap {self.si + 1} dari {len(self.stages)}   ·   ' + self.stages[min(self.si, len(self.stages) - 1)][1])
        if p in (5, 10):
            fail = p == 10
            path = QLineEdit(self.donepath)
            path.setReadOnly(True)
            fix(path, y=34)
            sha = label(self.sha or '—')
            sha.setTextInteractionFlags(Qt.TextSelectableByMouse)
            sha.setStyleSheet(f'font:13px "{mono}"')
            thumb = QLabel()
            pix = QPixmap(self.bootshot) if self.bootshot else QPixmap()
            if pix.isNull():
                pix = QPixmap(800, 450)
                pix.fill(QColor('#0b1016'))
                q = QPainter(pix)
                q.setPen(QColor('#eeeeee'))
                q.setFont(QFont(mono, 12))
                q.drawText(QRect(12, 8, 780, 438), Qt.AlignLeft, 'Tidak ada tangkapan layar.' if self.boot == 'skip' else 'Layar restore tidak muncul.')
                q.end()
            thumb.setPixmap(pix.scaledToWidth(260, Qt.SmoothTransformation))
            state, col, note = {'pass': ('Lulus', blue, f'Layar restore muncul dalam {self.bootsecs} detik.'),
                                'skip': ('Dilewati', gold, 'QEMU atau OVMF tidak ditemukan. ISO belum diuji boot.'),
                                'fail': ('Gagal', gold, 'Layar restore tidak muncul dalam batas waktu.')}[self.boot or 'skip']
            add(l, label('Lokasi ISO', b=True), row((path, 1), btn('Salin path', lambda: app.clipboard().setText(self.donepath), 'copy'), btn('Buka folder', lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.opts[0])), 'folder')),
                label('SHA-256', b=True), sha, line(),
                row(thumb, (row(label('Uji boot UEFI di QEMU', n=15, b=True), label(state, col, 14, True), label(note, muted, 12), label('OVMF   ·   x86_64   ·   RAM 4 GB', muted, 12), v=True), 1), g=20),
                notice('Jangan gunakan ISO ini sebelum uji boot lulus.', True) if fail else None, 1)
            self.actions = [btn('Simpan log', self.savelog, 'copy'), btn('Buat ISO baru', lambda: self.showpage(0)), btn('Uji ulang', self.retest, 'refresh', 'primary') if fail else btn('Tulis ke USB', lambda: self.tell('Tulis ISO ini ke USB dengan Rufus (skema GPT, UEFI, format NTFS) atau Ventoy. ISO ini tidak bisa ditulis dengan dd.'), 'usb', 'primary')]
            self.total.setText(sz(os.path.getsize(self.donepath)) + '   ·   ' + codec if os.path.exists(self.donepath) else codec)

    def winver_card(self):
        key = self.disks[self.disk].path
        info = self.winvers.get(key)
        if self.detecting:
            return notice('Membaca versi Windows pada disk sumber ...')
        if isinstance(info, list) and info:
            return notice('Windows di disk sumber\n' + '\n'.join(f'{self.pname(next(q for q in self.parts() if q.path == i["partition"]))}: ' + winver.advice(i) for i in info))
        if info == []:
            return notice('Tidak ditemukan instalasi Windows pada partisi NTFS disk ini.', True)
        if not self.need_root() and info is None:
            self.detect()
            return notice('Membaca versi Windows pada disk sumber ...')
        msg = {'izin': 'Izin administrator ditolak.', 'gagal': 'Deteksi gagal.'}.get(info, 'Versi Windows belum dideteksi. Perlu izin administrator untuk membaca disk.')
        return row(label(msg, muted, 12), 1, btn('Deteksi versi Windows', self.detect, 'shield'))

    # ---------- aksi
    def worker(self, *args):
        """Perintah untuk proses pekerja. Aplikasi beku (PyInstaller) memanggil dirinya sendiri."""
        if getattr(sys, 'frozen', False):
            cmd = [sys.executable, *args]
        else:
            cmd = [sys.executable, '-m', 'geassiso', *args]
        if LINUX and self.need_root():
            cmd = ['pkexec', 'env', 'PYTHONPATH=' + ROOT, *cmd] if not getattr(sys, 'frozen', False) else ['pkexec', *cmd]
        return cmd[0], cmd[1:]

    def need_root(self):
        if self.fixture or os.environ.get('GEASSISO_NO_ELEVATE'):
            return False
        if WINDOWS:
            import ctypes
            return not ctypes.windll.shell32.IsUserAnAdmin()
        return os.name == 'posix' and os.geteuid() != 0

    def elevate(self):
        """Windows: buka ulang aplikasi sebagai administrator (UAC), lalu tutup instansi ini."""
        import ctypes
        if getattr(sys, 'frozen', False):
            exe, params = sys.executable, ''
        else:
            exe, params = sys.executable, '-m geassiso'
        r = ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, params, None, 1)
        if r > 32:
            self.close()
        else:
            self.showpage(0 if self.disks else 6)

    def detect(self):
        if self.detecting or not self.disks:
            return
        if WINDOWS and self.need_root():
            self.showpage(9)
            return
        d = self.disks[self.disk]
        prog, args = self.worker('detect', *(['--disk-json', self.fixture] if self.fixture else ['--disk', d.path]))
        proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert('PYTHONPATH', ROOT)
        proc.setProcessEnvironment(env)
        proc.finished.connect(lambda code, _s, p=proc, key=d.path: self.ondetect(key, code, bytes(p.readAllStandardOutput()).decode(errors='replace')))
        self.detecting = True
        proc.start(prog, args)
        if self.page == 2:
            self.showpage(2)

    def ondetect(self, key, code, out):
        self.detecting = False
        try:
            self.winvers[key] = json.loads(out.strip().splitlines()[-1])
        except Exception:
            self.winvers[key] = 'izin' if code in (126, 127) else 'gagal'
        if self.page == 2:
            self.showpage(2)
    def selectdisk(self, i):
        self.disk = i
        self.reset_sel()
        self.showpage(0)

    def savelog(self):
        """Simpan log proses ke berkas teks untuk laporan masalah."""
        path, _ = QFileDialog.getSaveFileName(self, 'Simpan log', str(Path(self.opts[0]) / 'geass-iso-log.txt'), 'Teks (*.txt)', options=QFileDialog.DontUseNativeDialog)
        if path:
            head = f'Geass-ISO {__version__}\nSistem: {sys.platform}\nISO: {self.donepath or self.outpath()}\nSHA-256: {self.sha or "-"}\n'
            if self.err:
                head += 'Galat: ' + self.err + '\n'
            Path(path).write_text(head + '\n' + '\n'.join(self.logs) + '\n', encoding='utf-8')

    def rescan(self):
        if self.running:
            return
        self.scan()
        self.showpage(0 if self.disks else 6)

    def change(self, i, v):
        self.sel[i] = v
        self.showpage(1)

    def option(self, key, i):
        setattr(self, key, i)
        self.showpage(2)

    def pickdir(self, e):
        path = QFileDialog.getExistingDirectory(self, 'Pilih folder', self.opts[0] or QDir.homePath(), QFileDialog.ShowDirsOnly | QFileDialog.DontUseNativeDialog)
        if path:
            e.setText(QDir.toNativeSeparators(path))

    def pickiso(self, e):
        path, _ = QFileDialog.getOpenFileName(self, 'Pilih ISO Windows', QDir.homePath(), 'ISO (*.iso)', options=QFileDialog.DontUseNativeDialog)
        if path:
            e.setText(QDir.toNativeSeparators(path))

    def start(self):
        self.reset_run()
        if self.need_root():
            self.showpage(9)
        else:
            self.launch()

    def launch(self):
        ds = self.datasel()
        recs = [q for q in self.parts() if q.kind == 'recovery' and q.fs == 'ntfs']
        self.stages = [(f'capture {q.index}', 'Rekam ' + self.pname(q)) for q in ds + recs]
        self.stages += [('iso', 'Buat ISO'), ('sha256', 'Hitung SHA-256'), ('boot', 'Uji boot di QEMU')]
        self.running = True
        self.stage_t0 = __import__('time').time()
        d = self.disks[self.disk]
        work = os.path.join(self.opts[0], '.geassiso-work')
        args = ['build'] + (['--disk-json', self.fixture] if self.fixture else ['--disk', d.path])
        args += ['--parts', ','.join(str(q.index) for q in ds), '--template', self.opts[3], '--out', self.outpath(),
                 '--name', Path(self.opts[1]).stem, '--work', work, '--compress', CODECS[self.codec],
                 '--machine', '--sha256']
        if os.name == 'posix':
            args += ['--owner', str(os.getuid())]
        prog, args = self.worker(*args)
        self.proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert('PYTHONPATH', ROOT)
        self.proc.setProcessEnvironment(env)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.onout)
        self.proc.finished.connect(self.onexit)
        self.proc.start(prog, args)
        self.showpage(4)

    def onout(self):
        self.buf += bytes(self.proc.readAllStandardOutput()).decode(errors='replace')
        *lines, self.buf = self.buf.split('\n')
        for ln in lines:
            ln = ln.strip()
            if ln.startswith('@stage '):
                key = ln[7:]
                for i, (k, t) in enumerate(self.stages):
                    if k == key:
                        self.si, self.pct = i, 0
                        self.stage_t0 = __import__('time').time()
                        self.logs.append(t)
            elif ln.startswith('@pct '):
                self.pct = int(ln[5:])
            elif ln.startswith('@sha '):
                self.sha = ln[5:]
                self.logs.append('SHA-256 ' + self.sha)
            elif ln.startswith('@done '):
                self.donepath = ln[6:]
            elif ln.startswith('@info '):
                self.logs.append(ln[6:])
            elif ln:
                self.logs.append(ln)
        if self.page == 4 and not self.dialog and not self.rt.isActive():
            self.rt.start(250)

    def onexit(self, code, _status):
        if self.canceled:
            return
        if self.donepath and code == 0:
            self.si = len(self.stages) - 1
            self.logs.append('Uji boot di QEMU ...')
            self.thread = Boot(self.donepath)
            self.thread.result.connect(self.onboot)
            self.thread.start()
            self.showpage(4)
            return
        self.running = False
        tail = [x for x in self.logs if x.strip()][-6:]
        self.err = ('Izin administrator ditolak atau dibatalkan.' if code in (126, 127) else f'Proses berhenti dengan kode {code}.') + ('\n' + '\n'.join(tail) if tail else '')
        self.showpage(7)

    def onboot(self, state, shot, secs):
        self.running = False
        self.boot, self.bootshot, self.bootsecs = state, shot, secs
        self.showpage(10 if state == 'fail' else 5)

    def retest(self):
        self.running = True
        self.si = len(self.stages) - 1 if self.stages else 0
        self.thread = Boot(self.donepath)
        self.thread.result.connect(self.onboot)
        self.thread.start()
        self.showpage(4)

    def cancel(self):
        self.canceled = True
        if self.proc and self.proc.state() != QProcess.NotRunning:
            self.proc.terminate()
            QTimer.singleShot(3000, lambda: self.proc.kill() if self.proc.state() != QProcess.NotRunning else None)
        self.running = False
        self.showpage(0 if self.disks else 6)

    def prompt(self, p):
        auth = p == 9
        dlg = QDialog(self)
        self.dialog = dlg
        dlg.setWindowTitle('Autentikasi' if auth else 'Geass-ISO')
        dlg.setModal(True)
        dlg.setFixedWidth(466)
        a = layout(dlg, True, 22, 16)
        title = 'Izin administrator diperlukan' if auth else 'Batalkan perekaman?'
        text = ('Geass-ISO perlu dijalankan sebagai administrator untuk membaca disk dan membuat snapshot volume. Aplikasi akan dibuka ulang. Disk sumber tidak akan diubah.' if WINDOWS else 'Geass-ISO memerlukan izin administrator untuk membaca partisi disk. Disk sumber tidak akan diubah.') if auth else 'Progres perekaman akan hilang. Berkas sementara untuk ' + self.opts[1] + ' akan dihapus. Disk sumber tetap utuh.'
        t = label(text)
        t.setWordWrap(True)
        add(a, row(pic('shield' if auth else 'warn', blue if auth else gold, 28), label(title, n=17, b=True), 1), t)
        if auth:
            add(a, notice('Konfirmasi izin melalui dialog keamanan sistem. Geass-ISO tidak meminta kata sandi.'))
        no = btn('Batal' if auth else 'Lanjutkan proses', lambda: self.showpage(3 if auth else 4))
        yes = btn('Minta izin' if auth else 'Batalkan perekaman', (self.elevate if WINDOWS else self.launch) if auth else self.cancel, style='primary' if auth else 'danger')
        no.setDefault(True)
        yes.setAutoDefault(False)
        add(a, line(), row(1, no, yes))
        dlg.rejected.connect(lambda: QTimer.singleShot(0, lambda: self.showpage(3 if auth else 4)) if self.dialog == dlg else None)
        dlg.adjustSize()
        dlg.show()


def main():
    global app, face, mono
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    face = app.font().family()
    mono = QFontDatabase.systemFont(QFontDatabase.FixedFont).family()
    app.setApplicationName('Geass-ISO')
    app.setWindowIcon(QIcon(LOGO))
    app.setStyle('Fusion')
    w = Window()
    w.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
