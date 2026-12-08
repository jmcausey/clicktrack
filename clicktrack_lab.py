#!/usr/bin/env python3
"""Compatibility launcher for the MIDI pattern laboratory."""
from clicktrack_app.lab import *  # noqa: F401,F403
from clicktrack_app.lab import main

if __name__ == "__main__":
    raise SystemExit(main())
