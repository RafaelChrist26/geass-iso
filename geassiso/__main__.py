import sys

SUBCOMMANDS = {"disks", "detect", "build"}


def run(argv=None):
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
        from .gui import main
        main()


if __name__ == "__main__":
    run()
