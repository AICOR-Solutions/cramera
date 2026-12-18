"""
Moved to cramtract: ``cramera_protocol.query_steps`` is :mod:`cramtract.query_steps`,
every name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.query_steps

sys.modules[__name__] = cramtract.query_steps
