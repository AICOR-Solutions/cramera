"""
Moved to cramtract: ``cramera_protocol.registry`` is :mod:`cramtract.registry`, every
name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.registry

sys.modules[__name__] = cramtract.registry
