"""
Moved to cramtract: ``cramera_protocol.live_messages`` is
:mod:`cramtract.live_messages`, every name of it included, so existing imports keep
working.

Import it from cramtract in new code.
"""

import sys

import cramtract.live_messages

sys.modules[__name__] = cramtract.live_messages
