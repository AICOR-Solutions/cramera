"""
Moved to cramtract: ``cramera_protocol.laboratory.layout`` is
:mod:`cramtract.laboratory.layout`, every name of it included, so existing imports keep
working.

Import it from cramtract in new code.
"""

import sys

import cramtract.laboratory.layout

sys.modules[__name__] = cramtract.laboratory.layout
