"""Pure-function tests for scripts/ict_sweep_eval.py (spec 2026-11-08 §3.2)."""
import math
from types import SimpleNamespace

import numpy as np
import pandas as pd

from u2algo.legacy import ict_sweep_eval as ev

H4 = ev.TF_MS["4h"]


def _df(rows):
    """rows: (open, high, low, close) → frame indexed by 4h open times."""
    t = [i * H4 for i in range(len(rows))]
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=t)


# bar 2 = pivot low 7 (confirmed at bar 4 with size 2); bar 6 wicks to 6.5 and closes back above 7
BASE = [(10, 11, 9, 10), (10, 10.5, 8, 9), (9, 9.5, 7, 8), (8, 10, 8.5, 9.5), (9.5, 11, 9, 10.5), (10.5, 12, 10, 11.5)]


def test_leg_changes_confirms_pivot_low_after_size_bars():
    df = _df(BASE)
    ch = ev.leg_changes(df["high"].to_numpy(), df["low"].to_numpy(), 2)
    assert list(ch) == [0, 0, 0, 0, 1, 0]


def test_htf_sweep_wick_below_ssl_and_close_back_inside():
    df = _df(BASE + [(11.5, 11.6, 6.5, 10)])
    events, levels = ev.htf_sweeps(df, 2, H4)
    assert events == [ev.HtfSweep(dir=1, ext=6.5, t=6 * H4, visible_t=7 * H4)]
    assert math.isnan(levels.loc[7 * H4, "ssl"])            # swept → no longer a target
    assert levels.loc[6 * H4, "ssl"] == 7                   # visible after bar 5 closed: still unswept


def test_htf_close_through_consumes_level_without_event():
    df = _df(BASE + [(11.5, 11.6, 6.5, 6.8)])
    events, _ = ev.htf_sweeps(df, 2, H4)
    assert events == []


def test_swing_trend_returns_previous_bar_bias():
    # pivot high 12 (bar 5) confirmed at bar 7; bar 8 closes above 12 → bias 1 from bar 9 on (bias[1])
    rows = BASE + [(11.5, 11.6, 10.5, 11), (11, 11, 10.6, 10.8), (10.8, 12.6, 10.7, 12.5), (12.5, 13, 12.2, 12.8)]
    out = ev.swing_trend(_df(rows), 2)
    assert out[8] == 0 and out[9] == 1


def test_htf_wick_after_break_small_body_long_lower_wick():
    # break up at bar 8 (close 12.5 > pivot high 12), bar 9 = small body, long lower wick
    rows = BASE + [(11.5, 11.6, 10.5, 11), (11, 11, 10.6, 10.8), (10.8, 12.6, 10.7, 12.5), (12.4, 12.5, 11.0, 12.3)]
    wicks = ev.htf_wicks(_df(rows), 2, H4, wait=6, body_max=0.4, wick_mult=1.5, wick_min=0.4)
    assert len(wicks) == 1
    w = wicks[0]
    assert (w.dir, w.bt, w.btc, w.ext, w.wt, w.visible_t) == (1, 8 * H4, 9 * H4, 11.0, 9 * H4, 10 * H4)




def test_pick_targets_rr_floor_and_beyond_close():
    lv = [(101.5, "A"), (103.0, "B"), (104.0, "C"), (110.0, "D"), (99.0, "E")]
    tp1, tp2, s1, s2 = ev.pick_targets(1, 100.0, 2.0, 101.0, lv, 1.5)
    assert (tp1, s1, tp2, s2) == (103.0, "B", 104.0, "C")
    tp1, *_ = ev.pick_targets(1, 100.0, 2.0, 101.0, [(101.5, "A")], 1.5)
    assert math.isnan(tp1)
    # 104 is above entry and clears the R:R floor but sits below the close (105) → excluded
    tp1, tp2, s1, s2 = ev.pick_targets(1, 100.0, 2.0, 105.0, [(104.0, "X"), (106.0, "Y"), (108.0, "Z")], 1.5)
    assert (tp1, s1, tp2, s2) == (106.0, "Y", 108.0, "Z")


def _pos(**kw):
    p = ev.Pos(dir=1, entry=100.0, sl=98.0, tp1=103.0, tp2=106.0, open_i=0, open_t=0)
    for k, v in kw.items():
        setattr(p, k, v)
    return p


def test_position_tp1_then_breakeven():
    prm = ev.Params()
    p = _pos()
    assert not ev.position_step(p, 103.5, 99.0, 103.0, H4, False, prm)
    assert p.tp1_hit and p.sl_now == 100.0
    assert ev.position_step(p, 101.0, 99.9, 100.5, 2 * H4, False, prm)
    assert (p.why, p.r) == ("BE", 0.75)


def test_position_same_bar_sl_first_and_tp2():
    prm = ev.Params()
    p = _pos()
    assert ev.position_step(p, 104.0, 97.9, 100.0, H4, False, prm)
    assert (p.why, p.r) == ("SL", -1.0)
    q = _pos()
    ev.position_step(q, 103.5, 99.0, 103.0, H4, False, prm)
    assert ev.position_step(q, 106.5, 101.0, 106.0, 2 * H4, False, prm)
    assert q.why == "TP2" and math.isclose(q.r, 0.5 * 1.5 + 0.5 * 3.0)


def test_position_fill_bar_checks_stop_only():
    prm = ev.Params()
    p = _pos()
    assert not ev.position_step(p, 104.0, 99.0, 103.0, 0, True, prm)
    assert not p.tp1_hit


def test_find_choch_requires_extreme_kept_after_break():
    low = np.array([7.0, 6.5, 8.0, 8.5, 9.0, 8.8])
    high = low + 1.0
    b = ev.Brk(idx=3, t=3 * 900_000, dir=1, choch=True, ob=None)
    assert ev.find_choch([b], 1, 1 * 900_000, 6.5, 5, low, high) is b
    low2 = low.copy()
    low2[4] = 6.4                                            # sweep extreme taken after the CHoCH
    assert ev.find_choch([b], 1, 1 * 900_000, 6.5, 5, low2, low2 + 1.0) is None
    early = ev.Brk(idx=1, t=0, dir=1, choch=True, ob=None)   # broke before the sweep bar opened
    assert ev.find_choch([early], 1, 1 * 900_000, 6.5, 5, low, high) is None


def test_pine_fvg_threshold_rolling_window_and_na_warmup():
    o = np.array([10.0, 10.0, 10.0, 20.0, 10.0, 0.0, 10.0])
    c = np.array([11.0, 9.0, 12.0, 18.0, 10.0, 13.0, 10.0])
    delta, thr = ev.pine_fvg_threshold(o, c, window=3)
    # delta[t] = (c[t-1] - o[t-1]) / (o[t-1] * 100) for t ≥ 2; 0 for t < 2 and when open[t-1] == 0
    np.testing.assert_allclose(delta, [0.0, 0.0, -0.001, 0.002, -0.001, 0.0, 0.0], atol=1e-15)
    # thr = sum(|delta|, 3) / max(1, min(t, 3)) * 2; na until 3 bars exist
    assert np.isnan(thr[0]) and np.isnan(thr[1])
    np.testing.assert_allclose(thr[2:], [0.001 / 2 * 2, 0.003 / 3 * 2, 0.004 / 3 * 2, 0.003 / 3 * 2, 0.001 / 3 * 2],
                               rtol=1e-12)


def test_keep_fvg_uses_detection_bar_threshold():
    delta = np.array([0.0, 0.0, 0.003, -0.003, 0.001, 0.002])
    thr = np.array([np.nan, np.nan, 0.002, 0.002, np.nan, 0.002])
    assert ev.keep_fvg(1, 1, delta, thr)            # bull, detected at t=2: 0.003 > 0.002
    assert not ev.keep_fvg(2, 1, delta, thr)        # bull at t=3: delta negative
    assert ev.keep_fvg(2, -1, delta, thr)           # bear at t=3: 0.003 > 0.002
    assert not ev.keep_fvg(1, -1, delta, thr)       # bear at t=2: -delta negative
    assert not ev.keep_fvg(3, 1, delta, thr)        # na threshold → never kept (Pine na comparison is false)
    assert not ev.keep_fvg(4, 1, delta, thr)        # strict: delta == thr dropped


M15 = ev.TF_MS["15m"]


def _ob(top=100.0, bot=98.0, created_idx=4):
    return SimpleNamespace(top=top, bot=bot, mitigated_idx=-1, created_idx=created_idx)


def _chart(low, high, close, breaks=()):
    n = len(low)
    ch = ev.Chart(t=np.arange(n, dtype=np.int64) * M15, o=np.asarray(close, dtype=float), h=np.asarray(high, dtype=float),
                  l=np.asarray(low, dtype=float), c=np.asarray(close, dtype=float), atr14=np.ones(n), lux=None)
    ch.breaks = list(breaks)
    ch.break_idx = [b.idx for b in ch.breaks]
    return ch


# long sweep of ext 95 (HTF bar opened at bar 1), CHoCH up on bar 4 with OB 100/98; bar 4 dips to 99 and closes 102
LOW = [96.0, 96.0, 96.0, 97.0, 99.0, 99.5, 94.0, 94.0]
HIGH = [99.0, 99.0, 99.0, 100.0, 103.0, 102.0, 100.0, 100.0]
CLOSE = [97.0, 97.0, 97.0, 99.0, 102.0, 101.0, 95.0, 95.0]


def _emit(ch, i, prm, pending, bias, sw=None, bsl=120.0):
    cands, funnel = [], ev.Counter()
    ev._sweep_emit(ch, i, prm, sw, pending, cands, bias, funnel, bsl, math.nan)
    return cands, funnel


def test_sweep_emit_arms_ob_limit_with_pct_sl_and_consumes_sweep():
    prm = ev.Params()
    ob = _ob()
    ch = _chart(LOW, HIGH, CLOSE, [ev.Brk(4, 4 * M15, 1, True, ob)])
    bias = np.ones(len(LOW), dtype=int)
    pending: list = []
    sw = ev.HtfSweep(dir=1, ext=95.0, t=1 * M15, visible_t=2 * M15)
    cands, funnel = _emit(ch, 2, prm, pending, bias, sw)
    assert cands == [] and len(pending) == 1 and funnel["SEEN"] == 1      # no CHoCH yet → stays pending
    cands, funnel = _emit(ch, 4, prm, pending, bias)
    assert len(cands) == 1 and funnel["ARMED"] == 1
    cd = cands[0]
    assert cd.limit == ob.top and cd.src == "SWEEP_OB" and cd.dir == 1 and cd.created == 4
    assert math.isclose(cd.sl, min(95.0, ob.bot) * (1 - prm.sl_pct / 100))
    assert cd.tp1 == 120.0
    assert pending == []


def test_sweep_emit_drops_pending_on_bias_flip():
    ch = _chart(LOW, HIGH, CLOSE, [ev.Brk(4, 4 * M15, 1, True, _ob())])
    bias = np.ones(len(LOW), dtype=int)
    bias[4] = -1
    pending = [[1, 95.0, 1 * M15, 50]]
    cands, funnel = _emit(ch, 4, ev.Params(), pending, bias)
    assert funnel["PENDING_BIAS_FLIP"] == 1 and cands == [] and pending == []


def test_sweep_emit_rejects_zero_risk():
    ch = _chart(LOW, HIGH, CLOSE, [ev.Brk(4, 4 * M15, 1, True, _ob(top=98.0, bot=98.0))])
    pending = [[1, 98.0, 1 * M15, 50]]
    cands, funnel = _emit(ch, 4, ev.Params(sl_pct=0.0), pending, np.ones(len(LOW), dtype=int))
    assert funnel["SL_INVALID"] == 1 and cands == [] and pending == []


def test_sweep_emit_drops_pending_when_extreme_taken():
    ch = _chart(LOW, HIGH, CLOSE, [ev.Brk(4, 4 * M15, 1, True, _ob())])
    pending = [[1, 95.0, 1 * M15, 50]]
    cands, funnel = _emit(ch, 6, ev.Params(), pending, np.ones(len(LOW), dtype=int))   # bar 6 low 94 < 95
    assert funnel["TAKEN"] == 1 and cands == [] and pending == []


def test_simulate_fills_on_the_bar_after_arming():
    prm = ev.Params()
    ch = _chart(LOW, HIGH, CLOSE, [ev.Brk(4, 4 * M15, 1, True, _ob())])
    sweeps = [ev.HtfSweep(dir=1, ext=95.0, t=1 * M15, visible_t=2 * M15)]
    levels = pd.DataFrame({"bsl": [120.0], "ssl": [math.nan]}, index=[0])
    trades, funnel = ev.simulate(ch, "sweep", prm, sweeps, levels, [], np.ones(len(LOW), dtype=int))
    # armed on bar 4 whose low (99) trades through the 100 limit → not filled there; bar 5 fills; bar 6 stops out
    assert funnel["ARMED"] == 1 and funnel["FILLED"] == 1
    assert len(trades) == 1
    p = trades[0]
    assert (p.open_i, p.entry, p.close_i, p.why, p.r) == (5, 100.0, 6, "SL", -1.0)


def test_summarize_gross_and_net():
    a = ev.Pos(dir=1, entry=100.0, sl=98.0, tp1=103.0, tp2=math.nan, open_i=0, open_t=0)
    a.r = 1.5
    b = ev.Pos(dir=1, entry=100.0, sl=98.0, tp1=103.0, tp2=math.nan, open_i=0, open_t=0)
    b.r = -1.0
    s = ev.summarize([a, b], cost_frac=0.0006)
    assert (s["n"], s["wins"]) == (2, 1)
    assert math.isclose(s["avg_r"], 0.25)
    assert math.isclose(s["net_avg_r"], 0.25 - 2 * 0.0006 * 100.0 / 2.0)   # both sides, cost in R


def test_main_writes_report_before_print_and_forces_utf8():
    import inspect
    src = inspect.getsource(ev.main)
    assert "reconfigure(" in src
    assert src.index("write_text(") < src.index("print(text)")


# ─── 15m variant (operator 2026-11-08): no 1d bias, SL 0.2 % beyond the sweep extreme or the swept SSL/BSL level ─────
def test_htf_sweep_records_swept_level():
    df = _df(BASE + [(11.5, 11.6, 6.5, 10)])
    events, _ = ev.htf_sweeps(df, 2, H4)
    assert events[0].level == 7 and events[0].ext == 6.5


def test_sweep_emit_without_bias_registers_counter_trend_sweep_and_keeps_it():
    prm = ev.Params(use_bias=False)
    ch = _chart(LOW, HIGH, CLOSE, [ev.Brk(4, 4 * M15, 1, True, _ob())])
    bias = -np.ones(len(LOW), dtype=int)                     # 1d bear everywhere — ignored
    pending: list = []
    sw = ev.HtfSweep(dir=1, ext=95.0, t=1 * M15, visible_t=2 * M15, level=96.0)
    _emit(ch, 2, prm, pending, bias, sw)
    assert len(pending) == 1
    cands, funnel = _emit(ch, 4, prm, pending, bias)
    assert funnel["ARMED"] == 1 and funnel["PENDING_BIAS_FLIP"] == 0


def test_sweep_emit_sl_reference_level_vs_extreme():
    ob = _ob(top=100.0, bot=97.5)
    for ref, anchor in (("ext", 95.0), ("level", 96.0)):
        prm = ev.Params(use_bias=False, sl_pct=0.2, sl_ref=ref)
        ch = _chart(LOW, HIGH, CLOSE, [ev.Brk(4, 4 * M15, 1, True, ob)])
        pending = [[1, 95.0, 1 * M15, 50, 96.0]]
        cands, _ = _emit(ch, 4, prm, pending, np.zeros(len(LOW), dtype=int))
        assert len(cands) == 1 and math.isclose(cands[0].sl, anchor * (1 - 0.2 / 100)), ref


def test_simulate_ignores_bias_flip_when_bias_off():
    prm = ev.Params(use_bias=False)
    ch = _chart(LOW, HIGH, CLOSE, [ev.Brk(4, 4 * M15, 1, True, _ob())])
    sweeps = [ev.HtfSweep(dir=1, ext=95.0, t=1 * M15, visible_t=2 * M15, level=96.0)]
    levels = pd.DataFrame({"bsl": [120.0], "ssl": [math.nan]}, index=[0])
    trades, funnel = ev.simulate(ch, "sweep", prm, sweeps, levels, [], -np.ones(len(LOW), dtype=int))
    assert funnel.get("BIAS_FLIP", 0) == 0 and len(trades) == 1


def test_variant_sets():
    names = [v[0] for v in ev.variant_set("15m")]
    assert names == ["15m sw5 ext", "15m sw5 level", "15m sw50 ext", "15m sw50 level", "Wick 4h"]
    prm = dict((v[0], v[2]) for v in ev.variant_set("15m"))["15m sw5 level"]
    assert (prm.struct_tf, prm.swing_len, prm.use_bias, prm.sl_pct, prm.sl_ref, prm.min_rr) == ("15m", 5, False, 0.2, "level", 1.5)
    assert [v[0] for v in ev.variant_set("default")] == ["Sweep 4h", "Sweep 1h", "Wick 4h"]
