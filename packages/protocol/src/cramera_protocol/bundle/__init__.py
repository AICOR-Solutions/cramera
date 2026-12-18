"""
Moved to cramtract: ``cramera_protocol.bundle`` is :mod:`cramtract.bundle`, and each of
its modules, such as ``cramera_protocol.bundle.scene``, is the module of cramtract of
the same name, every name of it included, so existing imports keep working.

Import them from cramtract in new code.
"""

import importlib
import pkgutil
import sys

import cramtract.bundle

for _module in pkgutil.iter_modules(cramtract.bundle.__path__):
    sys.modules[f"{__name__}.{_module.name}"] = importlib.import_module(
        f"cramtract.bundle.{_module.name}"
    )

sys.modules[__name__] = cramtract.bundle
