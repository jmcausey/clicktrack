#!/usr/bin/env python3
"""ClickTrack application entry point."""

import argparse
import sys

from app import audio, game, lab


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="clicktrack",
        description="ClickTrack audio and music tools",
    )

    parser.add_argument(
        "tool",
        choices=("audio", "game", "lab"),
        help="Tool to run",
    )

    args, remaining = parser.parse_known_args(argv)

    commands = {
        "audio": audio.main,
        "game": game.main,
        "lab": lab.main,
    }

    return commands[args.tool](remaining)


if __name__ == "__main__":
    sys.exit(main())
