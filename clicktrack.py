#!/usr/bin/env python3
"""Compatibility launcher for ClickTrack audio analysis and export."""
from clicktrack_app.audio import *  # noqa: F401,F403
from clicktrack_app.audio import main

if __name__ == "__main__":
    raise SystemExit(main())
