"""
Moved to cramtract: ``cramera_protocol.robot_task`` is :mod:`cramtract.robot_task`,
every name of it included, so existing imports keep working.

Import it from cramtract in new code.
"""

import sys

import cramtract.robot_task

sys.modules[__name__] = cramtract.robot_task
