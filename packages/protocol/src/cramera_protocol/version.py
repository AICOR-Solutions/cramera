"""
Moved to cramtract: ``cramera_protocol.version`` is :mod:`cramtract.version`, every name
of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.version

sys.modules[__name__] = cramtract.version
