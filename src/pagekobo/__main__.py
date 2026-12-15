import sys

if __package__ in (None, ""):  # PyInstaller から直接実行された場合
    import os

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from pagekobo.app import run
else:
    from .app import run


def main() -> int:
    return run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
