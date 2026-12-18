"""
Moved to cramtract: ``cramera_protocol.timestamps`` is :mod:`cramtract.timestamps`,
every name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.timestamps

sys.modules[__name__] = cramtract.timestamps
