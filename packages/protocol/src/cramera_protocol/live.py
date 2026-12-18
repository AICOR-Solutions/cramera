"""
Moved to cramtract: ``cramera_protocol.live`` is :mod:`cramtract.live`, every name of it
included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.live

sys.modules[__name__] = cramtract.live
