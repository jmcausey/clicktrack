"""Command-line entry points for ClickTrack."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import audio, game, lab


def _root_parser() -> argparse.ArgumentParser:
    """Build the top-level command parser."""
    parser = argparse.ArgumentParser(
        prog="clicktrack",
        description="Audio analysis, rhythm training, and MIDI pattern tools.",
    )
    parser.add_argument("tool", choices=("audio", "game", "lab"), help="tool to run")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch to the audio tools, rhythm trainer, or MIDI pattern lab.

    Dispatch before parsing subcommand arguments so each subcommand owns its
    own --help option and argument parser.
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = _root_parser()
    commands = {"audio": audio.main, "game": game.main, "lab": lab.main}

    if not arguments or arguments[0] in ("-h", "--help"):
        parser.print_help()
        return 0

    command = arguments[0]
    if command not in commands:
        parser.parse_args(arguments[:1])

    return commands[command](arguments[1:])


def audio_main() -> int:
    """Run the audio-analysis CLI directly."""
    return audio.main()


def game_main() -> int:
    """Run the rhythm trainer directly."""
    return game.main()


def lab_main() -> int:
    """Run the MIDI pattern lab directly."""
    return lab.main()


if __name__ == "__main__":
    sys.exit(main())
