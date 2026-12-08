#!/usr/bin/env python3
"""Compatibility launcher and import alias for the MIDI pattern lab."""
import sys
from clicktrack_app import lab as _implementation

if __name__ == "__main__":
    raise SystemExit(_implementation.main())
sys.modules[__name__] = _implementation
