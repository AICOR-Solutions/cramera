"""
Moved to cramtract: ``cramera_protocol.document`` is :mod:`cramtract.document`, every
name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.document

sys.modules[__name__] = cramtract.document
