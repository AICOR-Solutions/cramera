"""
Moved to cramtract: ``cramera_protocol.geometry`` is :mod:`cramtract.geometry`, every
name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.geometry

sys.modules[__name__] = cramtract.geometry
