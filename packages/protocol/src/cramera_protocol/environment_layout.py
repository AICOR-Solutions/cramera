"""
Moved to cramtract: ``cramera_protocol.environment_layout`` is
:mod:`cramtract.environment_layout`, every name of it included, so existing imports keep
working.

Import it from cramtract in new code.
"""

import sys

import cramtract.environment_layout

sys.modules[__name__] = cramtract.environment_layout
