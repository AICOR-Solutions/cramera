"""
Moved to cramtract: ``cramera_protocol.rights`` is :mod:`cramtract.rights`, every name
of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.rights

sys.modules[__name__] = cramtract.rights
