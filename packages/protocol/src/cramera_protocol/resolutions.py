"""
Moved to cramtract: ``cramera_protocol.resolutions`` is :mod:`cramtract.resolutions`,
every name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.resolutions

sys.modules[__name__] = cramtract.resolutions
