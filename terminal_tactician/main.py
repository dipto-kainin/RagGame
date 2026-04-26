from __future__ import annotations

import argparse

from terminal_tactician.tui.app import run_textual_app
from terminal_tactician.tui.console import play_console


def main() -> None:
    parser = argparse.ArgumentParser(description="Terminal Tactician")
    parser.add_argument("--console", action="store_true", help="Run the Rich console fallback instead of Textual.")
    args = parser.parse_args()
    if args.console:
        play_console()
        return
    try:
        run_textual_app()
    except RuntimeError as exc:
        print(f"{exc}\nFalling back to console mode.\n")
        play_console()


if __name__ == "__main__":
    main()
