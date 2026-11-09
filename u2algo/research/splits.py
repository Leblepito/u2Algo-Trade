"""Time splits (spec §2.1). A (recipe, entry TF) runs once over the full window; each trade is attributed to the split
containing its open time (half-open ``[start, end)``); trades outside every split are dropped. The holdout is masked
unless explicitly opened (spec §2.6). Kronos-containing recipes are scored only from 2025-09-01 (Kronos training-data
overlap)."""
from __future__ import annotations

SPLITS = {"search": (1672531200000, 1751328000000),          # 2023-01-01 → 2025-07-01
          "validation": (1751328000000, 1777593600000),      # 2025-07-01 → 2026-05-01
          "holdout": (1777593600000, 1794096000000)}         # 2026-05-01 → 2026-11-08
KRONOS_SPLITS = {"search": (1756684800000, 1767225600000),   # 2025-09-01 → 2026-01-01
                 "validation": (1767225600000, 1777593600000),
                 "holdout": (1777593600000, 1794096000000)}


def recipe_uses_kronos(recipe) -> bool:
    """True when the recipe carries a Kronos filter (no such part exists before Plan B, so False for now)."""
    return getattr(recipe.filters, "kronos", None) is not None


def assign(trades: list, uses_kronos: bool, open_holdout: bool) -> dict[str, list]:
    """Trades per split by ``open_t`` (input order kept); the ``holdout`` key exists only if ``open_holdout``."""
    table = KRONOS_SPLITS if uses_kronos else SPLITS
    names = [k for k in table if k != "holdout" or open_holdout]
    out: dict[str, list] = {k: [] for k in names}
    for t in trades:
        for k in names:
            lo, hi = table[k]
            if lo <= t.open_t < hi:
                out[k].append(t)
                break
    return out
