"""
Moved to cramtract: ``cramera_protocol.validation`` is :mod:`cramtract.validation`,
every name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.validation

sys.modules[__name__] = cramtract.validation
