"""One paper-runner wake (``step``) and the wake schedule (spec §3; plan C Task 1).

Per symbol a wake loads its window through ``loader`` (the ``u2algo.data.klines.load`` signature), keeps the bars
closed by the last entry-TF close ``cut``, replays them with ``run_symbol`` (the gate model: fill rule ``through``) and
records the replay's lifecycle events (``SymbolResult.events``) that are new. It never re-implements engine logic.

- Window: for every interval the recipe needs (``required_intervals``) the last ``WINDOW_DAYS`` (30) days before
  ``cut``, preceded by the interval's warm-up ``WARMUP_DAYS``: entry TFs 10 days, 1h / 4h 60, 1d 200 — the fetch
  warm-up of the legacy evaluators the ported recipes were validated with (``scripts/parity_legacy.py``). On the test
  fixtures the paper events then equal a replay of the whole fixture (``tests/test_runner.py``); the window start still
  moves every wake, so a distant drift remains possible and is what the drift report measures. The interval of a set
  ``filters.atr_regime`` gets at least len + median_len + 1 of its bars (the ratio's len - 1 NaN ATR bars, median_len
  window bars and the read bar, one more for a window start inside a bar), in whole days; otherwise the check would
  fail-close every setup of the window.
- New event: at a bar after the symbol's mark (the last entry bar of its previous wake) and inside the 30 days, with an
  id ``f"{symbol}:{kind}:{t}:{dir}"`` (a ``CANCELLED`` + ``f":{armed_t}:{limit}"``: ``state.id_of``) not stored yet.
  Once emitted an event is final: an older bar replayed differently by a later window never emits again, and a bar the
  exchange had not published at the previous wake (the mark is the last bar actually loaded) emits at the next one. A
  downtime longer than 30 days loses the events in between.
- Baseline: the first wake of a symbol (no mark) records its window's events and positions as history without returning
  or notifying them, so a new runner does not send a month of old messages.

Each new event is sent to ``notifier`` after the symbol's wake is committed; a failed send is logged and the event stays
recorded. A symbol whose load or replay fails is logged and skipped; its mark stays, so the next wake catches up.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Callable, Optional

import pandas as pd

from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.recipe import Recipe
from u2algo.runner.state import Store, id_of
from u2algo.timeframes import TF_MS

log = logging.getLogger("u2algo.runner")
DAY_MS = 86_400_000
WINDOW_DAYS = 30
WARMUP_DAYS = {"3m": 10, "5m": 10, "15m": 10, "1h": 60, "4h": 60, "1d": 200}
WAKE_DELAY_MS = 15_000                      # wake at each entry-TF close + 15 s

Loader = Callable[[str, str, int, int], pd.DataFrame]


def next_wake(now_ms: int, entry_tf: str) -> int:
    """The first entry-TF close + 15 s (UTC-aligned) strictly after ``now_ms``."""
    tf = TF_MS[entry_tf]
    return ((now_ms - WAKE_DELAY_MS) // tf + 1) * tf + WAKE_DELAY_MS


def window(recipe: Recipe, entry_tf: str, now_ms: int) -> tuple[int, dict[str, tuple[int, int]]]:
    """(``cut``, {interval: [first open time, ``cut``)}): ``cut`` = the last entry-TF close at or before ``now_ms``."""
    tf = TF_MS[entry_tf]
    cut = now_ms // tf * tf
    start = cut - WINDOW_DAYS * DAY_MS
    warm = {iv: WARMUP_DAYS[iv] for iv in required_intervals(recipe, entry_tf)}
    a = recipe.filters.atr_regime
    if a is not None:
        warm[a.tf] = max(warm[a.tf], -(-(a.len + a.median_len + 1) * TF_MS[a.tf] // DAY_MS))
    return cut, {iv: (start - days * DAY_MS, cut) for iv, days in warm.items()}


def _utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def _px(x: Optional[float]) -> str:
    return "-" if x is None else f"{x:.8g}"


def text(ev: dict, recipe_name: str, entry_tf: str) -> str:
    """The notification of one event."""
    kind = ev["kind"]
    if kind == "ARMED":
        body = f"limit {_px(ev['limit'])} SL {_px(ev['sl'])} TP1 {_px(ev['tp1'])} TP2 {_px(ev['tp2'])}"
    elif kind == "FILLED":
        body = f"entry {_px(ev['entry'])} SL {_px(ev['sl'])} TP1 {_px(ev['tp1'])} TP2 {_px(ev['tp2'])}"
    elif kind == "TP1":
        body = f"TP1 {_px(ev['tp1'])} hit, stop now {_px(ev['sl'])}"
    elif kind == "CANCELLED":
        body = f"limit {_px(ev['limit'])} cancelled ({ev['reason']})"
    else:
        body = f"{ev['r']:+.2f} R ({ev['why']}), entry {_px(ev['entry'])}"
    side = "LONG" if ev["dir"] == 1 else "SHORT"
    return (f"[u2Algo paper {recipe_name} {entry_tf}] {ev['symbol']} {side} {kind}: {body} | bar close "
            f"{_utc(ev['t'] + TF_MS[entry_tf])} UTC")


def _wake(recipe: Recipe, cfg: RunConfig, symbol: str, now_ms: int, store: Store, loader: Loader,
          forecaster=None) -> list[dict]:
    """Replay one symbol and record its new events; those to notify (none on the baseline wake)."""
    cut, bounds = window(recipe, cfg.entry_tf, now_ms)
    data = {}
    for iv, (lo, hi) in bounds.items():
        df = loader(symbol, iv, lo, hi)
        data[iv] = df[(df.index >= lo) & (df.index + TF_MS[iv] <= cut)]
        if data[iv].empty:
            raise RuntimeError(f"no closed {iv} bars in [{_utc(lo)}, {_utc(cut)}) UTC")
    mark = store.mark(symbol)
    start = cut - WINDOW_DAYS * DAY_MS
    events = [{"id": id_of(symbol, e), "symbol": symbol, **e}
              for e in run_symbol(recipe, cfg, data, symbol, forecaster=forecaster).events
              if e["t"] >= start and (mark is None or e["t"] > mark)]
    added = store.record(symbol, events, int(data[cfg.entry_tf].index[-1]))
    if mark is None:
        log.info("%s: baseline wake at %s UTC: %d event(s) of the last %d days recorded as history, not notified",
                 symbol, _utc(cut), len(added), WINDOW_DAYS)
        return []
    return added


def step(recipe: Recipe, entry_tf: str, symbols: list[str], now_ms: int, store: Store, notifier,
         loader: Loader, forecaster=None) -> list[dict]:
    """One wake at ``now_ms`` over ``symbols``: the new events (``ARMED``, ``FILLED``, ``TP1``, ``CLOSED`` with r
    and why, ``CANCELLED`` with reason), each recorded in ``store`` and sent to ``notifier`` (``.send(text)``).
    ``forecaster``: the engine's ``filters.kronos`` forecaster (``u2algo.kronos.http.forecaster_for``; None: the
    default, never asked by a recipe without that filter)."""
    cfg = RunConfig(entry_tf=entry_tf)
    new: list[dict] = []
    for symbol in symbols:
        try:
            added = _wake(recipe, cfg, symbol, now_ms, store, loader, forecaster)
        except Exception as e:  # noqa: BLE001 — one symbol must not stop the others; logged, retried next wake
            log.error("%s: wake at %s UTC failed: %s: %s", symbol, _utc(now_ms), type(e).__name__, e, exc_info=True)
            continue
        for ev in added:
            try:
                notifier.send(text(ev, recipe.name, entry_tf))
            except Exception as e:  # noqa: BLE001 — paper state is the record; a lost message is only logged
                log.warning("%s: notification of %s failed: %s", symbol, ev["id"], e)
        new += added
    return new
