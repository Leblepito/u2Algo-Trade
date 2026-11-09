"""Pure-function tests for scripts/ict_pin_fvg_eval.py (spec docs/superpowers/specs/2026-11-08-pin-sweep-fvg-design.md)."""
import math
from types import SimpleNamespace

import numpy as np
import pandas as pd

from u2algo.legacy import ict_pin_fvg_eval as pe
from u2algo.legacy import ict_sweep_eval as ev

H1 = ev.TF_MS["1h"]
M15 = ev.TF_MS["15m"]
M5 = pe.M5


def _df(rows, step):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=[i * step for i in range(len(rows))])


def _bars(rows):
    a = np.array(rows, dtype=float)
    return a[:, 0], a[:, 1], a[:, 2], a[:, 3]


# ─── 1. pin bars ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_pin_bars_both_directions_and_rejects():
    rows = [
        (10.0, 10.5, 7.0, 10.2),     # long pin: body 0.2, lower wick 3.0 of range 3.5
        (10.0, 13.0, 9.8, 9.9),      # short pin: body 0.1, upper wick 3.0 of range 3.2
        (10.0, 11.0, 9.0, 10.8),     # body 0.8 = 40 % but lower wick 1.0 < 1.5 × body → none
        (10.0, 11.0, 9.0, 10.0),     # doji with equal wicks → ambiguous, skipped
        (10.0, 11.0, 8.8, 10.0),     # doji, lower wick longer → long
        (10.0, 10.0, 10.0, 10.0),    # zero range
        (10.0, 12.0, 8.0, 11.5),     # body 1.5 > 40 % of range 4 → none
    ]
    pins = pe.pin_bars(_df(rows, H1))
    assert [(p.dir, p.t, p.low, p.high) for p in pins] == [
        (1, 0, 7.0, 10.5), (-1, H1, 9.8, 13.0), (1, 4 * H1, 8.8, 11.0)]


# ─── 2. 15m sweep inside the pin ──────────────────────────────────────────────────────────────────────────────────────
def test_sweep_in_pin_requires_same_direction_and_open_inside_the_hour():
    pin = pe.Pin(dir=1, t=H1, low=7.0, high=10.5)
    inside = ev.HtfSweep(dir=1, ext=7.2, t=H1 + 2 * M15, visible_t=H1 + 3 * M15, level=7.5)
    first = ev.HtfSweep(dir=1, ext=7.0, t=H1 + M15, visible_t=H1 + 2 * M15, level=7.6)
    nxt = ev.HtfSweep(dir=1, ext=6.9, t=2 * H1, visible_t=2 * H1 + M15)
    before = ev.HtfSweep(dir=1, ext=6.9, t=H1 - M15, visible_t=H1)
    short = ev.HtfSweep(dir=-1, ext=11.0, t=H1 + M15, visible_t=H1 + 2 * M15)
    assert pe.sweep_in_pin(pin, [before, first, inside, nxt]) is first      # earliest sweep inside the hour
    assert pe.sweep_in_pin(pin, [before, nxt, short]) is None
    assert pe.sweep_in_pin(pe.Pin(-1, H1, 7.0, 10.5), [inside, short]) is short


# ─── 3. 15m displacement = a candle structure leaving an FVG (operator 2026-11-08; the 1.5×ATR rule is removed) ──────
# sweep bar 0 (high 12.0), ext 9.0. Bull FVG at 3rd candle k: low[k] > high[k-2] and close[k-1] > high[k-2] (Pine/LuxAlgo,
# no size threshold); the middle candle k-1 must lie in s+1..s+4, so k ∈ s+2..s+5.
DISP = [(9.5, 12.0, 9.0, 11.9), (11.0, 11.2, 10.5, 10.8), (10.8, 13.0, 10.7, 12.9), (12.9, 13.0, 12.5, 12.8),
        (12.8, 13.0, 12.5, 12.9), (12.9, 15.0, 12.8, 14.9)]


def test_fvg_displacement_found_within_window():
    o, h, l, c = _bars(DISP)
    assert pe.fvg_displacement(o, h, l, c, 0, 1, 9.0) == (3, "")      # low[3] 12.5 > high[1] 11.2, close[2] 12.9 > 11.2


def test_fvg_displacement_needs_gap_and_middle_candle_beyond():
    rows = list(DISP)
    rows[3] = (12.9, 13.0, 11.1, 12.8)                       # low 11.1 < high[1] 11.2 → no gap at k = 3
    rows[4] = (12.8, 13.0, 12.9, 12.95)                      # k = 4: low 12.9 < high[2] 13.0 → no gap
    rows[5] = (12.9, 15.0, 12.95, 14.9)                      # k = 5: low 12.95 < high[3] 13.0 → no gap
    o, h, l, c = _bars(rows)
    assert pe.fvg_displacement(o, h, l, c, 0, 1, 9.0) == (5, "NO_15M_FVG")
    gap_no_body = list(DISP)
    gap_no_body[2] = (10.8, 13.0, 10.7, 11.0)                # middle candle closes at 11.0 < high[1] 11.2
    o, h, l, c = _bars(gap_no_body)
    assert pe.fvg_displacement(o, h, l, c, 0, 1, 9.0)[1] == "NO_15M_FVG"
    o, h, l, c = _bars(DISP[:2])
    assert pe.fvg_displacement(o, h, l, c, 0, 1, 9.0) == (1, "NO_15M_FVG")   # data ends


def test_fvg_displacement_window_is_middle_candle_within_four_bars():
    rows = [DISP[0]] + [(11.0, 11.2, 10.5, 10.8)] * 5 + [(10.8, 13.0, 10.7, 12.9), (12.9, 13.0, 12.5, 12.8)]
    o, h, l, c = _bars(rows)                                 # gap would complete at k = 7 (middle 6 = s + 6): too late
    assert pe.fvg_displacement(o, h, l, c, 0, 1, 9.0) == (5, "NO_15M_FVG")


def test_fvg_displacement_ext_taken_before_it():
    rows = list(DISP)
    rows[1] = (11.0, 11.2, 8.9, 10.8)                        # trades below ext 9.0 before the gap completes
    o, h, l, c = _bars(rows)
    assert pe.fvg_displacement(o, h, l, c, 0, 1, 9.0) == (1, "DISP_TAKEN")


def test_fvg_displacement_short_mirrored():
    rows = [(12.0, 12.5, 11.0, 11.2), (11.2, 11.4, 9.5, 9.6), (9.6, 10.5, 9.0, 9.1)]
    o, h, l, c = _bars(rows)                                 # high[2] 10.5 < low[0] 11.0, close[1] 9.6 < 11.0
    assert pe.fvg_displacement(o, h, l, c, 0, -1, 12.5) == (2, "")
    h2 = h.copy()
    h2[1] = 12.6                                             # trades above ext 12.5 first
    assert pe.fvg_displacement(o, h2, l, c, 0, -1, 12.5) == (1, "DISP_TAKEN")


# ─── 1–3 combined: setup timing (no look-ahead) ───────────────────────────────────────────────────────────────────────
def _b15(rows):
    o, h, l, c = _bars(rows)
    return pe.Bars15(t=np.arange(len(rows), dtype=np.int64) * M15, o=o, h=h, l=l, c=c)


def test_build_setups_maps_pin_and_displacement_to_5m_close_bars():
    # 15m bars: hour 0 = bars 0..3 (pin low 9.0 on bar 1, the sweep bar); displacement on bar 5 (s + 4)
    rows15 = [(10.0, 10.2, 9.8, 10.0), (10.0, 10.1, 9.0, 9.9), (9.9, 10.1, 9.6, 10.0), (10.0, 10.3, 9.9, 10.2),
              (10.2, 10.3, 10.0, 10.1), (10.1, 12.0, 10.0, 11.9), (11.9, 12.0, 11.8, 11.9), (11.9, 12.0, 11.8, 11.9)]
    pins = [pe.Pin(dir=1, t=0, low=9.0, high=10.3), pe.Pin(dir=-1, t=H1, low=10.0, high=12.0)]
    sweeps = [ev.HtfSweep(dir=1, ext=9.0, t=M15, visible_t=2 * M15, level=9.5)]
    t5 = np.arange(3 * len(rows15), dtype=np.int64) * M5
    setups, funnel = pe.build_setups(pins, sweeps, _b15(rows15), t5)
    assert funnel["PINS"] == 2 and funnel["NO_SWEEP"] == 1
    assert len(setups) == 1
    s = setups[0]
    # pin known on the 5m bar closing its hour (open 55 min → index 11); the 15m FVG completes on 15m bar 6 (low 11.8 >
    # high[4] 10.3, middle bar 5 = s + 4) and is known on the 5m bar whose close is 7 × 15m (index 20) — NOT where it opens (18)
    assert (s.dir, s.pin_t, s.ext, s.sweep_t, s.reg_i, s.act_i, s.deadline, s.fail) == (1, 0, 9.0, M15, 11, 20, 20 + 48, "")


def test_build_setups_failed_displacement_is_known_when_window_closes():
    rows15 = [(10.0, 10.2, 9.0, 10.0)] + [(10.0, 10.2, 9.8, 10.1)] * 6
    sweeps = [ev.HtfSweep(dir=1, ext=9.0, t=0, visible_t=M15, level=9.5)]
    setups, _ = pe.build_setups([pe.Pin(1, 0, 9.0, 10.2)], sweeps, _b15(rows15),
                                np.arange(3 * len(rows15), dtype=np.int64) * M5)
    s = setups[0]
    assert s.fail == "NO_15M_FVG" and s.fail_i == 3 * 6 - 1            # last 3rd candle s + 5 = 5 closes at 6 × 15m (5m #17)


# ─── 5. FVG pick ──────────────────────────────────────────────────────────────────────────────────────────────────────
FVGS = [(1, 1, 101.0, 100.0, 99),      # (detect_i, dir, top, bot, mitigated_i) — before the sweep (start 2)
        (3, 1, 103.0, 102.0, 99),
        (5, 1, 105.0, 104.0, 7),       # mitigated at bar 7
        (6, -1, 107.0, 106.0, 99),     # bearish
        (9, 1, 109.0, 108.0, 99)]      # detected after the CHoCH break bar (8)


def test_pick_fvg_most_recent_unmitigated_between_sweep_and_break():
    assert pe.pick_fvg(FVGS, 1, 2, 8, 6) == FVGS[2]
    assert pe.pick_fvg(FVGS, 1, 2, 8, 7) == FVGS[1]
    assert pe.pick_fvg(FVGS, 1, 4, 8, 7) is None
    assert pe.pick_fvg(FVGS, -1, 2, 8, 8) == FVGS[3]
    assert pe.pick_fvg(FVGS, 1, 2, 9, 9) == FVGS[4]           # break bar inclusive


# ─── 8. TP = opposite 15m OB / BB ─────────────────────────────────────────────────────────────────────────────────────
def _ob(top, bot, created, mit=-1):
    return SimpleNamespace(top=top, bot=bot, created_idx=created, mitigated_idx=mit)


T15 = np.arange(20, dtype=np.int64) * M15
OBS = [(_ob(106.0, 105.0, 2), -1),             # bearish OB, unmitigated → 105
       (_ob(111.0, 110.0, 3, 4), 1),           # bullish OB broken at 4 = BB → 110
       (_ob(105.0, 104.0, 1, 5), -1),          # bearish OB mitigated at 5 → gone from j = 5
       (_ob(99.0, 98.0, 1), 1),                # bullish unmitigated (same side) → not a target
       (_ob(103.0, 102.5, 6), -1),             # bearish OB created on 15m bar 6 (closes at 7 × 15m)
       (_ob(130.0, 129.0, 2), -1)]


def test_tp_ob_bb_nearest_and_next_with_rr_gate():
    tp1, tp2, why = pe.tp_ob_bb(OBS, T15, 6 * M15, 1, 100.0, 101.0, 2.0)          # last closed 15m bar j = 5
    assert (tp1, tp2, why) == (105.0, 110.0, "")
    tp1, tp2, why = pe.tp_ob_bb(OBS, T15, 7 * M15, 1, 100.0, 101.0, 2.0)          # j = 6 → 102.5 is nearest, RR 1.25
    assert math.isnan(tp1) and why == "RR_LT_MIN"
    tp1, _, why = pe.tp_ob_bb([(_ob(105.0, 104.5, 1), -1)], T15, 6 * M15, 1, 100.0, 101.0, 2.5)   # RR exactly 1.8
    assert math.isnan(tp1) and why == "RR_LT_MIN"
    tp1, tp2, why = pe.tp_ob_bb([(_ob(105.0, 104.6, 1), -1)], T15, 6 * M15, 1, 100.0, 101.0, 2.5)  # single target
    assert tp1 == 104.6 and math.isnan(tp2) and why == ""
    tp1, _, why = pe.tp_ob_bb(OBS, T15, 6 * M15, 1, 100.0, 106.0, 2.0)            # beyond max(entry, close)
    assert tp1 == 110.0
    assert pe.tp_ob_bb([], T15, 6 * M15, 1, 100.0, 101.0, 2.0)[2] == "NO_TARGET"


def test_tp_ob_bb_short_mirrored():
    obs = [(_ob(95.0, 94.0, 1), 1), (_ob(91.0, 90.0, 1, 2), -1), (_ob(97.0, 96.0, 1), -1)]
    assert pe.tp_ob_bb(obs, T15, 6 * M15, -1, 100.0, 99.0, 2.0)[:2] == (95.0, 91.0)


def test_tp_ob_bb_no_lookahead_on_15m_ob():
    # the OB created on 15m bar 6 must not exist on the 5m bar closing 5 min before that 15m bar closes
    only = [(_ob(103.0, 102.5, 6), -1), (_ob(130.0, 129.0, 2), -1)]
    assert pe.tp_ob_bb(only, T15, 7 * M15 - M5, 1, 100.0, 101.0, 2.0)[0] == 129.0
    assert pe.tp_ob_bb(only, T15, 7 * M15, 1, 100.0, 101.0, 2.0)[2] == "RR_LT_MIN"


# ─── 10. simulate on closed 5m bars ───────────────────────────────────────────────────────────────────────────────────
SIM = [(97.0, 98.0, 95.5, 97.0), (97.0, 101.0, 96.5, 100.5), (100.5, 103.0, 100.2, 102.5),
       (102.5, 103.0, 99.8, 102.0),    # touches 100 — would fill a limit armed before the displacement is known
       (102.0, 103.0, 101.0, 102.5), (102.5, 103.0, 101.0, 102.5),   # bar 5: displacement known → arm
       (102.5, 103.0, 99.5, 101.0),    # fill (touch 100 and ce 99.5)
       (101.0, 113.0, 100.5, 112.0),   # TP1 112 → SL to BE
       (112.0, 121.0, 111.0, 120.0)] + [(120.0, 120.5, 119.5, 120.0)] * 6


def _bars5(rows, breaks=(), fvgs=()):
    o, h, l, c = _bars(rows)
    b = pe.Bars5(t=np.arange(len(rows), dtype=np.int64) * M5, o=o, h=h, l=l, c=c)
    b.breaks = list(breaks)
    b.break_idx = [x.idx for x in b.breaks]
    b.fvgs = list(fvgs)
    return b


def _setup(**kw):
    d = dict(dir=1, pin_t=0, ext=95.0, sweep_t=0, reg_i=1, act_i=5, deadline=53, fail="", fail_i=-1)
    d.update(kw)
    return pe.Setup(**d)


SIM_OBS = [(_ob(113.0, 112.0, 0), -1), (_ob(121.0, 120.0, 0), -1)]
SIM_T15 = np.arange(10, dtype=np.int64) * M15


def _sim(rows=SIM, setups=None, entry="touch", prm=pe.PRM):
    b = _bars5(rows, [ev.Brk(2, 2 * M5, 1, True, None)], [(2, 1, 100.0, 99.0, len(rows))])
    return pe.simulate(b, setups if setups is not None else [_setup()], SIM_OBS, SIM_T15, entry, prm)


def test_simulate_arms_only_after_displacement_known_and_fills_next_bar():
    trades, funnel = _sim()
    assert funnel["SEEN"] == 1 and funnel["ARMED"] == 1 and funnel["FILLED"] == 1
    assert len(trades) == 1
    p = trades[0]
    risk = 100.0 - 95.0 * (1 - 0.002)
    assert (p.open_i, p.entry, p.tp1, p.tp2, p.why) == (6, 100.0, 112.0, 120.0, "TP2")
    assert math.isclose(p.sl, 95.0 * 0.998) and math.isclose(p.r, 0.5 * 12.0 / risk + 0.5 * 20.0 / risk)


def test_simulate_ce_entry_is_fvg_midpoint():
    trades, _ = _sim(entry="ce")
    assert len(trades) == 1 and trades[0].entry == 99.5 and trades[0].open_i == 6


def test_simulate_taken_before_choch_and_timeout():
    rows = list(SIM)
    rows[4] = (102.0, 103.0, 94.0, 102.5)                    # below ext 95 on bar 4 (setup active from bar 4)
    _, funnel = _sim(rows, [_setup(act_i=4)])
    assert funnel["TAKEN"] == 1 and funnel.get("ARMED", 0) == 0
    b = _bars5(SIM, [], [(2, 1, 100.0, 99.0, len(SIM))])     # no CHoCH at all
    _, funnel = pe.simulate(b, [_setup(deadline=8)], SIM_OBS, SIM_T15, "touch", pe.PRM)
    assert funnel["CHOCH_TIMEOUT"] == 1


def test_simulate_newer_same_direction_pin_replaces_pending():
    _, funnel = _sim(setups=[_setup(act_i=20), _setup(pin_t=H1, reg_i=3, act_i=5)])
    assert funnel["REPLACED"] == 1 and funnel["ARMED"] == 1


def test_simulate_expiry_and_missed():
    rows = [r if k < 6 else (102.5, 103.0, 101.0, 102.5) for k, r in enumerate(SIM)]   # never pulls back
    _, funnel = _sim(rows, prm=ev.Params(timeout=2, use_bias=False))
    assert funnel["EXPIRED"] == 1
    rows[7] = (102.5, 113.0, 101.0, 112.0)                   # TP1 traded before the fill
    _, funnel = _sim(rows)
    assert funnel["MISSED"] == 1


def test_simulate_failed_displacement_dropped_at_fail_bar():
    _, funnel = _sim(setups=[_setup(act_i=10 ** 9, fail="NO_15M_FVG", fail_i=4)])
    assert funnel["NO_15M_FVG"] == 1 and funnel.get("ARMED", 0) == 0


def test_default_lifecycle_params():
    assert (pe.PRM.timeout, pe.PRM.tp1_close_pct, pe.PRM.move_sl_to_be, pe.PRM.max_hold_hours) == (288, 50.0, True, 36)
    assert ev.TF_MS["5m"] == M5 == 300_000


def test_main_writes_report_before_print_and_forces_utf8():
    import inspect
    src = inspect.getsource(pe.main)
    assert "reconfigure(" in src
    assert src.index("write_text(") < src.index("print(text)")
