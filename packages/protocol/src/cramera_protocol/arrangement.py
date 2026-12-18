"""
Moved to cramtract: ``cramera_protocol.arrangement`` is :mod:`cramtract.arrangement`,
every name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.arrangement

sys.modules[__name__] = cramtract.arrangement
