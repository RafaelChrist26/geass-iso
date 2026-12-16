import os
import sys

SUBCOMMANDS = {"disks", "detect", "build"}


def _crashlog():
    """Catat galat ke berkas. Tanpa excepthook sendiri, PyQt5 menutup aplikasi diam-diam saat ada galat di slot."""
    import faulthandler
    import traceback
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
    d = os.path.join(base, "Geass-ISO")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "crash.log")
    f = open(path, "a", buffering=1, encoding="utf-8")
    faulthandler.enable(f)  # crash native (segfault) ikut tercatat

    def hook(t, v, tb):
        f.write("\n--- galat ---\n" + "".join(traceback.format_exception(t, v, tb)))
    sys.excepthook = hook


def run(argv=None):
    # Aplikasi Windows tanpa konsol (PyInstaller --windowed): stdout/stderr bisa None bila tidak dialihkan.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in SUBCOMMANDS:
        from .cli import main
        main(argv)
    elif argv and argv[0] in ("-h", "--help"):
        from .cli import main
        main(["--help"])
    elif argv and argv[0] in ("-V", "--version"):
        from . import __version__
        print(__version__)
    else:
        _crashlog()
        from .gui import main
        main()


if __name__ == "__main__":
    run()
