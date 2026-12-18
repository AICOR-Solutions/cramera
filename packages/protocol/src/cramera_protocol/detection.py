"""
Moved to cramtract: ``cramera_protocol.detection`` is :mod:`cramtract.detection`, every
name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.detection

sys.modules[__name__] = cramtract.detection
