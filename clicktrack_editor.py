#!/usr/bin/env python3
"""Compatibility import alias for the optional Qt piano-roll editor."""
import sys
from clicktrack_app import editor as _implementation

sys.modules[__name__] = _implementation
