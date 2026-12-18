"""
Moved to cramtract: ``cramera_protocol.site`` is :mod:`cramtract.site`, every name of it
included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.site

sys.modules[__name__] = cramtract.site
