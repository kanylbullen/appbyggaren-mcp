"""Entry point: ``appbyggaren-mcp`` / ``python -m appbyggaren_mcp``."""

from .server import run


def main() -> None:
    run()


if __name__ == "__main__":
    main()
