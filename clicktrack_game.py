#!/usr/bin/env python3
"""Compatibility launcher for the interactive rhythm trainer."""
from clicktrack_app.game import *  # noqa: F401,F403
from clicktrack_app.game import main

if __name__ == "__main__":
    raise SystemExit(main())
