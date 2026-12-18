"""
Moved to cramtract: ``cramera_protocol.laboratory.cabinet`` is
:mod:`cramtract.laboratory.cabinet`, every name of it included, so existing imports keep
working.

Import it from cramtract in new code.
"""

import sys

import cramtract.laboratory.cabinet

sys.modules[__name__] = cramtract.laboratory.cabinet
