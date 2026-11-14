"""NaN-safe dataclass equality and hashing.

Several engine dataclasses use ``math.nan`` as "absent" (``Trade.tp2`` for a single target, ``Setup.level`` /
``range_*`` / ``box_*`` for other trigger kinds). Up to Python 3.12 a generated ``__eq__`` compared field tuples, whose
identity shortcut made two ``math.nan`` fields equal. Python 3.13 compares the fields one by one, so ``nan == nan`` is
False and equal setups / trades compare unequal. These helpers restore the intended semantics on every version: two
NaN floats are equal, everything else compares as before.
"""
from __future__ import annotations

import math
from dataclasses import fields


def _is_nan(x) -> bool:
    return isinstance(x, float) and math.isnan(x)


def nan_safe_eq(a, b):
    """Field-wise ``==`` over the compared dataclass fields, NaN equal to NaN; NotImplemented for another class."""
    if a.__class__ is not b.__class__:
        return NotImplemented
    for f in fields(a):
        if not f.compare:
            continue
        x, y = getattr(a, f.name), getattr(b, f.name)
        if x is y or (_is_nan(x) and _is_nan(y)):
            continue
        if x != y:
            return False
    return True


def nan_safe_hash(obj) -> int:
    """Hash consistent with ``nan_safe_eq``: every NaN field hashes alike (``hash(nan)`` is per object since 3.10)."""
    return hash(tuple(None if _is_nan(v) else v
                      for v in (getattr(obj, f.name) for f in fields(obj) if f.compare)))
