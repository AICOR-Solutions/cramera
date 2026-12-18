"""
Moved to cramtract: ``cramera_protocol.exceptions`` is :mod:`cramtract.exceptions`,
every name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.exceptions

sys.modules[__name__] = cramtract.exceptions
