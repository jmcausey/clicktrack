"""Command-line entry points for ClickTrack."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import audio, game, lab


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch to the audio tools, rhythm trainer, or MIDI pattern lab."""
    parser = argparse.ArgumentParser(
        prog="clicktrack",
        description="Audio analysis, rhythm training, and MIDI pattern tools.",
    )
    parser.add_argument("tool", choices=("audio", "game", "lab"), help="tool to run")
    args, remaining = parser.parse_known_args(argv)
    commands = {"audio": audio.main, "game": game.main, "lab": lab.main}
    return commands[args.tool](remaining)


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
