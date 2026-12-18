"""
Moved to cramtract: ``cramera_protocol.grounding`` is :mod:`cramtract.grounding`, every
name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.grounding

sys.modules[__name__] = cramtract.grounding
