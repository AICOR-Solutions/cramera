"""
Moved to cramtract: ``cramera_protocol.reach`` is :mod:`cramtract.reach`, every name of
it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.reach

sys.modules[__name__] = cramtract.reach
