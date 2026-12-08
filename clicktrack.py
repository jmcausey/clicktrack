#!/usr/bin/env python3
"""Compatibility launcher and import alias for ClickTrack audio tools."""
import sys
from clicktrack_app import audio as _implementation

if __name__ == "__main__":
    raise SystemExit(_implementation.main())
sys.modules[__name__] = _implementation
