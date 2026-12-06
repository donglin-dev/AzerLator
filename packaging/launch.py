import sys


def main() -> int:
    if sys.argv[1:] == ["--mouse-helper"]:
        from azerlator.mouse_helper import main as run
    else:
        from azerlator.__main__ import main as run
    return run()


if __name__ == "__main__":
    sys.exit(main())
