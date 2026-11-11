"""Part ``filters.atr_regime`` (H-e2-i6-15m-1): arm only inside a band of the tf ATR over its own recent median.

``{tf, len, median_len, lo, hi}`` (all five required, no other key; tf an interval, len / median_len integers > 0, lo a
number > 0, hi a number > lo; bool rejected). On the closed ``tf`` frame atr = RMA true-range ATR(len)
(``u2algo.smc.luxalgo._rma_atr``, first len - 1 values NaN) and ratio[k] = atr[k] / median(atr[k - median_len .. k - 1])
(the median_len bars closed before bar k, without k). At arming bar i the read bar k is the last tf bar with
open + TF_MS[tf] <= t[i] + TF_MS[entry_tf]; the setup arms only when lo <= ratio[k] <= hi, else funnel ``VOL_REGIME``,
also when k < 0, k < median_len, atr[k] or a window value is NaN or the median is <= 0 (fail-closed). The check sits in
``core._Run.arm`` after RR_GT_MAX and before the Kronos veto. Unset (absent or null) it is off and left out of
``recipe_hash``; ``required_intervals`` adds its tf; the paper runner's warm-up of that tf covers len + median_len + 1
tf bars."""
import copy
import dataclasses
import math
import warnings
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.__main__ import main
from u2algo.engine import core
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.parts import entry as entry_part
from u2algo.parts import tp as tp_part
from u2algo.parts.entry import Zone
from u2algo.parts.filters import VOL_REGIME, atr_ratio, regime_ratio, vol_regime
from u2algo.parts.kronos_filter import KronosFilter
from u2algo.parts.tp import RR_GT_MAX, Targets
from u2algo.parts.trigger import Setup
from u2algo.recipe import AtrRegime, Filters, Kronos, SessionUtc, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.runner import paper
from u2algo.smc.luxalgo import _rma_atr
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
PINNED_HASHES = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
                 "pin_fvg_ce": "afa1e4be0f4b"}           # before this part existed (tests/test_recipe.py)
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
# the request's two challengers = their bases + filters.atr_regime
BASES = {"e2-i6-s3-regime-1": ROOT / "recipes" / "wick_4h.yaml", "e2-i6-s3-regime-2": GEN / "e2-i3-comparator-2.yaml"}
BASE_HASHES = {"e2-i6-s3-regime-1": "2f7ff8bf04e4", "e2-i6-s3-regime-2": "96894ab9f518"}
REQUEST = {"e2-i6-s3-regime-1": {"tf": "4h", "len": 14, "median_len": 500, "lo": 0.8, "hi": 1.25},
           "e2-i6-s3-regime-2": {"tf": "1h", "len": 14, "median_len": 500, "lo": 0.5, "hi": 0.8}}
BLOCK = REQUEST["e2-i6-s3-regime-1"]
H, M15, H4, DAY = TF_MS["1h"], TF_MS["15m"], TF_MS["4h"], TF_MS["1d"]
T0 = 1756684800000                                      # 2025-09-01 00:00 UTC: Kronos forecasts allowed from here
KRONOS = {"tf": "1h", "lookback": 48, "pred_len": 4, "min_move_pct": 0.5, "sample_count": 1, "seed": 7}


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    raw["filters"]["atr_regime"] = copy.deepcopy(value)
    return raw


def _without(path):
    raw = copy.deepcopy(_raw(path))
    raw["filters"].pop("atr_regime", None)
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", RECIPES)
def test_unset_atr_regime_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.filters.atr_regime is None and null.filters.atr_regime is None
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == [] and absent.filters == null.filters


@pytest.mark.parametrize("name", sorted(BASES))
def test_the_request_bases_keep_their_hash(name):
    path = BASES[name]
    assert recipe_hash(load_recipe(path)) == recipe_hash(parse_recipe(_with(path, None))) == BASE_HASHES[name]


@pytest.mark.parametrize("path", sorted((ROOT / "recipes").glob("*.yaml")) + sorted(GEN.glob("*.yaml")),
                         ids=lambda p: p.stem)
def test_every_recipe_on_disk_hashes_as_with_a_null_key(path):
    """Also the uncommitted ones of this iteration; a file that does not load (it waits for another part) or that sets
    the key (it changes the logic) is skipped."""
    raw = _raw(path)
    if (raw.get("filters") or {}).get("atr_regime") is not None:
        pytest.skip(f"{path.name} sets filters.atr_regime")
    try:
        r = load_recipe(path)
    except ValueError as e:
        pytest.skip(f"{path.name} does not load here: {e}")
    assert recipe_hash(parse_recipe(_with(path, None))) == recipe_hash(r)


def test_atr_regime_loads_from_the_filters_block():
    r = parse_recipe(_with(_path("wick_4h"), BLOCK))
    a = r.filters.atr_regime
    assert a == AtrRegime(tf="4h", len=14, median_len=500, lo=0.8, hi=1.25)
    assert isinstance(a.len, int) and isinstance(a.median_len, int) and isinstance(a.lo, float)
    assert r.filters.bias_1d.len == 25 and r.filters.kronos is None and r.filters.session_utc is None
    ints = parse_recipe(_with(_path("wick_4h"), {**BLOCK, "lo": 1, "hi": 2})).filters.atr_regime
    assert (ints.lo, ints.hi) == (1.0, 2.0) and isinstance(ints.lo, float) and isinstance(ints.hi, float)


def test_atr_regime_defaults_to_off_and_session_utc_stays_the_last_filters_field():
    assert Filters().atr_regime is None
    names = [f.name for f in dataclasses.fields(Filters)]
    assert names[-1] == "session_utc" and "atr_regime" in names
    assert [f.name for f in dataclasses.fields(AtrRegime)] == ["tf", "len", "median_len", "lo", "hi"]
    f = Filters(None, None, 0.5, SessionUtc(8, 17))                 # the earlier keys keep their positional order
    assert (f.min_risk_pct, f.session_utc, f.atr_regime) == (0.5, SessionUtc(8, 17), None)


def test_set_atr_regime_is_one_diff_entry_and_logic_for_the_hash():
    base, r = load_recipe(_path("wick_4h")), parse_recipe(_with(_path("wick_4h"), BLOCK))
    assert recipe_hash(base) == "2f7ff8bf04e4" and recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("filters.atr_regime", None, BLOCK)]
    assert diff_recipes(r, base) == [("filters.atr_regime", BLOCK, None)]
    assert recipe_hash(parse_recipe(_with(_path("wick_4h"), dict(BLOCK)))) == recipe_hash(r)
    hashes = {recipe_hash(r)}
    for k, v in (("tf", "1h"), ("len", 21), ("median_len", 499), ("lo", 0.81), ("hi", 1.3)):
        hashes.add(recipe_hash(parse_recipe(_with(_path("wick_4h"), {**BLOCK, k: v}))))
    assert len(hashes) == 6


def test_cli_diff_lists_atr_regime(tmp_path, capsys):
    p = tmp_path / "wick_4h.yaml"
    p.write_text(yaml.safe_dump(_with(_path("wick_4h"), BLOCK), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("wick_4h")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        'filters.atr_regime: null -> {"tf": "4h", "len": 14, "median_len": 500, "lo": 0.8, "hi": 1.25}']


@pytest.mark.parametrize("value, msg", [
    ({**BLOCK, "lo": 1.25, "hi": 0.8}, r"filters\.atr_regime: hi must be > lo"),
    ({**BLOCK, "lo": 1.0, "hi": 1.0}, r"filters\.atr_regime: hi must be > lo"),
    ({**BLOCK, "lo": 0}, r"filters\.atr_regime\.lo: must be > 0"),
    ({**BLOCK, "lo": -0.5}, r"filters\.atr_regime\.lo: must be > 0"),
    ({**BLOCK, "len": 0}, r"filters\.atr_regime\.len: must be > 0"),
    ({**BLOCK, "len": -14}, r"filters\.atr_regime\.len: must be > 0"),
    ({**BLOCK, "median_len": 0}, r"filters\.atr_regime\.median_len: must be > 0"),
    ({**BLOCK, "median_len": True}, r"filters\.atr_regime\.median_len: expected an integer"),
    ({**BLOCK, "len": 14.0}, r"filters\.atr_regime\.len: expected an integer"),
    ({**BLOCK, "len": "14"}, r"filters\.atr_regime\.len: expected an integer"),
    ({**BLOCK, "lo": True}, r"filters\.atr_regime\.lo: expected a number"),
    ({**BLOCK, "hi": "1.25"}, r"filters\.atr_regime\.hi: expected a number"),
    ({**BLOCK, "hi": None}, r"filters\.atr_regime\.hi: expected a number"),
    ({**BLOCK, "tf": "7m"}, r"filters\.atr_regime\.tf: invalid value '7m'"),
    ({**BLOCK, "tf": None}, r"filters\.atr_regime\.tf: invalid value None"),
    ({k: v for k, v in BLOCK.items() if k != "hi"}, r"filters\.atr_regime\.hi: missing key"),
    ({k: v for k, v in BLOCK.items() if k != "tf"}, r"filters\.atr_regime\.tf: missing key"),
    ({}, r"filters\.atr_regime\.median_len: missing key"),
    ({**BLOCK, "x": 1}, r"filters\.atr_regime\.x: unknown key"),
    ([14, 500, 0.8, 1.25], r"filters\.atr_regime: expected a mapping"),
    (0.8, r"filters\.atr_regime: expected a mapping"),
])
def test_invalid_atr_regime_rejected(value, msg):
    with pytest.raises(ValueError, match=msg):
        parse_recipe(_with(_path("wick_4h"), value))


def test_invalid_atr_regime_is_listed_with_the_other_errors():
    raw = _with(_path("wick_4h"), {**BLOCK, "len": 0, "lo": 0, "hi": -1.0})
    raw["lifecycle"]["expiry_h"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    msg = str(e.value)
    for want in ("filters.atr_regime.len: must be > 0", "filters.atr_regime.lo: must be > 0",
                 "filters.atr_regime: hi must be > lo", "lifecycle.expiry_h"):
        assert want in msg, want
    raw = _with(_path("wick_4h"), {**BLOCK, "tf": "7m", "x": 1})
    raw["filters"]["min_risk_pct"] = "0.5"
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    msg = str(e.value)
    assert "filters.atr_regime.tf: invalid value" in msg and "filters.atr_regime.x: unknown key" in msg
    assert "filters.min_risk_pct" in msg


@pytest.mark.parametrize("value", [{**BLOCK, "lo": 1e-9, "hi": 1e9}, {**BLOCK, "lo": 1.0, "hi": 1.0000001},
                                   {**BLOCK, "len": 1, "median_len": 1}, *({**BLOCK, "tf": tf} for tf in TF_MS)])
def test_valid_atr_regime_accepted(value):
    a = parse_recipe(_with(_path("wick_4h"), value)).filters.atr_regime
    assert dataclasses.asdict(a) == {k: (float(v) if k in ("lo", "hi") else v) for k, v in value.items()}


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_atr_regime(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    base = load_recipe(BASES[name])
    assert recipe_hash(base) == BASE_HASHES[name]
    block = REQUEST[name]
    assert diff_recipes(base, load_recipe(path)) == [("filters.atr_regime", None, block), ("name", base.name, name)]
    capsys.readouterr()
    assert main(["diff", str(BASES[name]), str(path)]) == 0
    line = ('filters.atr_regime: null -> {"tf": "%s", "len": %d, "median_len": %d, "lo": %r, "hi": %r}'
            % (block["tf"], block["len"], block["median_len"], block["lo"], block["hi"]))
    assert capsys.readouterr().out.splitlines()[1:] == [line, f'name: "{base.name}" -> "{name}"']


def test_required_intervals_add_the_regime_tf_once():
    pin = parse_recipe(_with(BASES["e2-i6-s3-regime-2"], REQUEST["e2-i6-s3-regime-2"]))   # pin_sweep 1h / sweep 15m
    ivs = required_intervals(pin, "5m")
    assert ivs.count("1h") == 1 and ivs == required_intervals(load_recipe(BASES["e2-i6-s3-regime-2"]), "5m")
    wick = parse_recipe(_with(_path("wick_4h"), BLOCK))
    assert required_intervals(wick, "15m") == ["15m", "4h", "1d"]
    assert required_intervals(parse_recipe(_with(_path("wick_4h"), {**BLOCK, "tf": "1h"})), "15m") == \
        ["15m", "4h", "1d", "1h"]
    assert required_intervals(parse_recipe(_with(_path("pin_fvg_touch"), {**BLOCK, "tf": "4h"})), "5m")[-1] == "4h"
    for name in RECIPES:                                            # unset: unchanged
        base = load_recipe(_path(name))
        assert required_intervals(base, "15m") == required_intervals(parse_recipe(_with(_path(name), None)), "15m")


def test_run_symbol_needs_the_regime_interval():
    rec = parse_recipe(_with(_path("wick_4h"), {**BLOCK, "tf": "1h"}))
    data = {iv: pd.read_parquet(DATA / f"SOLUSDT_{iv}.parquet") for iv in ("15m", "4h", "1d")}
    with pytest.raises(ValueError, match=r"lacks interval\(s\) \['1h'\]"):
        run_symbol(rec, RunConfig(entry_tf="15m"), data, "SOLUSDT")


# ---- the part ------------------------------------------------------------------------------------------------------

def _cfg(lo=0.8, hi=1.25, tf="4h", median_len=500, length=14):
    return AtrRegime(tf=tf, len=length, median_len=median_len, lo=lo, hi=hi)


def _closes(n, tf="4h"):
    """Close times of n consecutive tf bars opening from T0."""
    return T0 + (np.arange(n, dtype=np.int64) + 1) * TF_MS[tf]


def _decide(cfg, atr, k):
    """``vol_regime`` at the close of tf bar k (the bar read is k) of the ratio of an injected ATR series."""
    close = _closes(len(atr))
    return vol_regime(cfg, atr_ratio(np.asarray(atr, dtype=float), cfg.median_len), close, int(close[k]))


def test_off_never_vetoes():
    for ratio, close in ((np.array([np.nan]), _closes(1)), (np.array([]), np.array([], dtype=np.int64))):
        assert vol_regime(None, ratio, close, T0) is None and vol_regime(None, ratio, close, T0 + DAY) is None


def test_ratio_is_atr_over_the_median_of_the_bars_before_it():
    atr = np.r_[np.full(13, np.nan), np.ones(500), 2.0]
    r = atr_ratio(atr, 500)
    assert r[513] == 2.0 and np.isnan(r[:513]).all()               # median of atr[13..512] = 1.0, bar k excluded
    assert _decide(_cfg(0.8, 1.25), atr, 513) == VOL_REGIME
    assert _decide(_cfg(0.8, 2.0), atr, 513) is None                # inclusive upper bound
    assert _decide(_cfg(2.0, 3.0), atr, 513) is None                # inclusive lower bound
    assert _decide(_cfg(0.8, 1.999), atr, 513) == VOL_REGIME
    atr = np.r_[np.full(13, np.nan), np.ones(501)]
    assert atr_ratio(atr, 500)[513] == 1.0
    assert _decide(_cfg(0.8, 1.25), atr, 513) is None
    assert _decide(_cfg(0.5, 0.8), atr, 513) == VOL_REGIME
    assert _decide(_cfg(1.0, 1.25), atr, 513) is None


def test_the_median_window_is_the_median_len_bars_before_k():
    atr = np.r_[np.full(13, np.nan), np.ones(300), np.full(200, 3.0), 2.0]       # median of 300 x 1, 200 x 3 = 1.0
    assert atr_ratio(atr, 500)[513] == 2.0
    atr = np.r_[np.full(13, np.nan), np.full(5, 100.0), np.ones(500), 2.0]       # the 100s are outside the window
    assert atr_ratio(atr, 500)[518] == 2.0
    atr = np.r_[np.ones(4), 9.0, 4.0]                                            # even window: mean of the middle two
    assert atr_ratio(atr, 4)[4] == 9.0 and atr_ratio(atr, 4)[5] == 4.0 / 1.0
    assert atr_ratio(np.r_[1.0, 3.0, 2.0, 5.0, 4.0], 3)[3] == 5.0 / 2.0


def test_fail_closed_on_a_short_window():
    wide = _cfg(1e-9, 1e9)
    atr = np.r_[np.full(13, np.nan), np.ones(501)]
    assert _decide(wide, atr, 512) == VOL_REGIME                    # window atr[12..511] holds the NaN at 12
    assert _decide(wide, atr, 513) is None
    flat = np.ones(600)
    assert _decide(wide, flat, 499) == VOL_REGIME                   # k < median_len
    assert _decide(wide, flat, 500) is None
    assert all(_decide(wide, flat, k) == VOL_REGIME for k in (0, 1, 250, 498))


@pytest.mark.parametrize("pos, armed", [(-500, False), (-250, False), (-1, False), (0, False), (-501, True)])
def test_fail_closed_on_a_nan_in_the_window_or_on_the_bar(pos, armed):
    atr = np.r_[np.full(13, np.nan), np.ones(600)]
    k = 600
    atr[k + pos] = np.nan
    assert _decide(_cfg(1e-9, 1e9), atr, k) == (None if armed else VOL_REGIME)


def test_fail_closed_on_a_zero_median_without_a_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert _decide(_cfg(1e-9, 1e9), np.zeros(600), 550) == VOL_REGIME          # 0 / 0
        atr = np.r_[np.zeros(500), 1.0]
        assert np.isnan(atr_ratio(atr, 500)[500])                                   # x / 0
        assert _decide(_cfg(1e-9, 1e9), atr, 500) == VOL_REGIME
        flat_bars = pd.DataFrame({"open": 5.0, "high": 5.0, "low": 5.0, "close": 5.0, "volume": 1.0},
                                 index=pd.Index(T0 + np.arange(600, dtype=np.int64) * H4, name="t"))
        r = regime_ratio(flat_bars, 14, 500)
        assert np.isnan(r).all()
    atr = np.r_[np.ones(500), 0.0]                                  # a zero ATR over a positive median: ratio 0 < lo
    assert atr_ratio(atr, 500)[500] == 0.0 and _decide(_cfg(1e-9, 1e9), atr, 500) == VOL_REGIME


def test_fail_closed_before_the_first_tf_bar_closed():
    close = _closes(600)
    ratio = np.ones(600)
    wide = _cfg(1e-9, 1e9)
    assert vol_regime(wide, ratio, close, int(close[0]) - 1) == VOL_REGIME          # k < 0
    assert vol_regime(wide, ratio, close, T0) == VOL_REGIME
    assert vol_regime(wide, ratio, close, int(close[0])) is None                     # bar 0 closes exactly then
    assert vol_regime(wide, np.array([]), np.array([], dtype=np.int64), T0 + DAY) == VOL_REGIME
    empty = pd.DataFrame({k: pd.Series(dtype=float) for k in ("open", "high", "low", "close", "volume")},
                         index=pd.Index(np.array([], dtype=np.int64), name="t"))
    assert len(regime_ratio(empty, 14, 500)) == 0


def _bars(n, t0=T0, tf="4h", rng=None):
    """n tf bars from t0; range 1.0 around 100 (or a seeded random walk with ``rng``)."""
    if rng is None:
        o = c = np.full(n, 100.0)
        h, l = o + 0.5, o - 0.5
    else:
        c = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, n)))
        o = np.r_[100.0, c[:-1]]
        h = np.maximum(o, c) * (1 + rng.uniform(0.0, 0.01, n))
        l = np.minimum(o, c) * (1 - rng.uniform(0.0, 0.01, n))
    idx = pd.Index(t0 + np.arange(n, dtype=np.int64) * TF_MS[tf], name="t")
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": 1.0}, index=idx)


def test_constant_range_ratio_is_one_after_the_warm_up():
    r = regime_ratio(_bars(600), 14, 500)
    assert np.isnan(r[:513]).all() and (r[513:] == 1.0).all()


def _brute(df, length, median_len):
    """ratio per bar by the definition: atr[k] / np.median(atr[k - median_len:k]), NaN when undefined."""
    atr = _rma_atr(df["high"].to_numpy(float), df["low"].to_numpy(float), df["close"].to_numpy(float), length)
    out = np.full(len(atr), np.nan)
    for k in range(median_len, len(atr)):
        w = atr[k - median_len:k]
        if np.isnan(w).any() or np.isnan(atr[k]):
            continue
        m = np.median(w)
        if m > 0:
            out[k] = atr[k] / m
    return out


@pytest.mark.parametrize("tf, length, median_len", [("4h", 14, 500), ("4h", 14, 50), ("1h", 14, 500), ("1h", 7, 33)])
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_regime_ratio_matches_the_definition_on_the_fixtures(symbol, tf, length, median_len):
    df = pd.read_parquet(DATA / f"{symbol}_{tf}.parquet")
    got, want = regime_ratio(df, length, median_len), _brute(df, length, median_len)
    assert len(got) == len(df) and np.isfinite(want).sum() > 0
    np.testing.assert_allclose(got, want, rtol=1e-12, equal_nan=True)


def test_regime_ratio_matches_the_definition_on_a_random_walk():
    df = _bars(900, rng=np.random.default_rng(3))
    np.testing.assert_allclose(regime_ratio(df, 14, 500), _brute(df, 14, 500), rtol=1e-12, equal_nan=True)


# ---- no look-ahead: the tf bar read at an entry bar's close ---------------------------------------------------------

D1 = T0 + 600 * H4                                      # a UTC midnight: 600 4h bars of history before it


def _clock_frame(edit_high=None):
    """602 4h bars from T0 (range 1.0); bar 600 opens at D1 (00:00), bar 599 at 20:00 the day before."""
    df = _bars(602)
    if edit_high is not None:
        df.iloc[600, df.columns.get_loc("high")] = edit_high
        df.iloc[600, df.columns.get_loc("low")] = 100.0 - (edit_high - 100.0)
    return df


def _clock_decision(df, open_t, entry_tf="15m", cfg=None):
    cfg = cfg or _cfg(0.8, 1.25)
    return vol_regime(cfg, regime_ratio(df, cfg.len, cfg.median_len), df.index.to_numpy(np.int64) + H4,
                      open_t + TF_MS[entry_tf])


def test_the_bar_read_is_the_last_tf_bar_closed_by_the_entry_bar_close():
    close = _clock_frame().index.to_numpy(np.int64) + H4
    ratio = np.ones(602)
    ratio[600] = 2.0                                                # only the 00:00 bar is out of the band
    cfg = _cfg(0.8, 1.25)
    for hh, mm, want in ((2, 30, None), (0, 0, None), (3, 30, None), (3, 45, VOL_REGIME), (4, 0, VOL_REGIME),
                         (7, 30, VOL_REGIME)):
        open_t = D1 + hh * H + mm * 60_000
        assert vol_regime(cfg, ratio, close, open_t + M15) == want, (hh, mm)
    assert vol_regime(cfg, ratio, close, D1 + 3 * H + 55 * 60_000 + TF_MS["5m"]) == VOL_REGIME   # 5m bar 03:55
    assert vol_regime(cfg, ratio, close, D1 + 3 * H + 50 * 60_000 + TF_MS["5m"]) is None         # 5m bar 03:50


def test_a_forming_tf_bar_does_not_change_the_decision():
    calm, wild = _clock_frame(), _clock_frame(edit_high=150.0)     # the 00:00 bar's range 1 -> 100
    assert _clock_decision(calm, D1 + 2 * H + 30 * 60_000) is None
    assert _clock_decision(wild, D1 + 2 * H + 30 * 60_000) is None  # 02:30 reads 20:00 (closed 00:00)
    assert _clock_decision(calm, D1 + 3 * H + 45 * 60_000) is None
    assert _clock_decision(wild, D1 + 3 * H + 45 * 60_000) == VOL_REGIME          # 03:45 closes 04:00: reads 00:00
    r_calm, r_wild = regime_ratio(calm, 14, 500), regime_ratio(wild, 14, 500)
    np.testing.assert_array_equal(r_calm[:600], r_wild[:600])


# ---- the engine hook (_Run.arm on a stub run with a real Targets on a stubbed pool) ----------------------------------

class _Fake:
    """Forecaster stub (agrees with longs); records every call."""

    def __init__(self):
        self.calls = []

    def predict_close(self, symbol, tf, ctx_df, pred_len, sample_count, seed):
        self.calls.append(ctx_df)
        return float(ctx_df["close"].iloc[-1]) * 1.01


def _hourly(n=100):
    k = np.arange(n)
    close = 100.0 + 0.01 * k
    idx = pd.Index(T0 + k.astype(np.int64) * H, name="t")
    return pd.DataFrame({"open": close, "high": close + 0.2, "low": close - 0.2, "close": close, "volume": 1.0},
                        index=idx)


def _recipe(band=(0.8, 1.25), max_rr=None, max_pending=6, **filters):
    """wick_4h with filters.atr_regime (tf 1h) ``band`` (None = off); the stop is the setup extreme exactly."""
    raw = _raw(_path("wick_4h"))
    raw["sl"] = {"anchor": "ext", "buffer_pct": 0.0, "buffer_atr": None}
    raw["tp"].update(min_rr=1.5, max_rr=max_rr)
    raw["lifecycle"]["max_pending"] = max_pending
    raw["filters"] = dict(filters)
    if band is not None:
        raw["filters"]["atr_regime"] = {"tf": "1h", "len": 14, "median_len": 500, "lo": band[0], "hi": band[1]}
    return parse_recipe(raw)


def _targets(monkeypatch, recipe, pools):
    """A real ``Targets`` of ``recipe`` whose pool is the next of ``pools`` (prices, tagged OB) on each ``pick``."""
    it = iter(pools)
    monkeypatch.setattr(tp_part, "tp_levels",
                        lambda ch, j, d, with_liq, bsl, ssl: [(p, "OB") for p in next(it)])
    tg = Targets.__new__(Targets)
    tg.cfg, tg.pool, tg.with_liq, tg.src, tg.j = recipe.tp, set(recipe.tp.pool), False, None, None
    tg.bsl = tg.ssl = np.full(4, math.nan)
    return tg


ARM_T = T0 + 80 * H                                     # the stub's arming bar opens here; closes ARM_T + 15m


def _ratio_at_arm(value):
    """Ratio per 1h bar from T0 (81 bars): ``value`` on bar 79 (closed at ARM_T, the bar read at ARM_T + 15m) and
    NaN on the forming bar 80, so reading it would fail-close."""
    ratio = np.full(81, 1.0)
    ratio[79], ratio[80] = value, np.nan
    return ratio, T0 + (np.arange(81, dtype=np.int64) + 1) * H


def _run(monkeypatch, recipe, pools, ratio=1.0, d=1, kronos=None, cands=()):
    """A stub run on one closed 15m bar; zone limit 100, close 100.5 (long) / 99.5 (short)."""
    zone = Zone(100.0, 99.9, 100.0) if d == 1 else Zone(100.1, 100.0, 100.0)
    monkeypatch.setattr(entry_part, "find_zone", lambda cfg, ch, i, s, brk: zone)
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = recipe, "through", M15, kronos
    run.ch = SimpleNamespace(t=np.array([ARM_T], dtype=np.int64), c=np.array([100.0 + 0.5 * d]), atr14=np.ones(1))
    run.funnel, run.cands, run.pending, run.events = Counter(), list(cands), [], []
    run.targets = _targets(monkeypatch, recipe, pools)
    a = recipe.filters.atr_regime
    if a is not None:
        run.regime = (a, *_ratio_at_arm(ratio))
    return run


def _setup(d=1, key=7):
    return Setup(dir=d, key=key, ext=100.0 - d, anchor_t=0, reg_i=0, act_i=0, win_i=0)    # stop 99 / 101: risk 1


def _arm(monkeypatch, recipe, ratio, d=1, kronos=None, levels=None):
    levels = levels or ([101.8, 103.0] if d == 1 else [98.2, 97.0])
    run = _run(monkeypatch, recipe, [levels], ratio, d, kronos=kronos)
    run.arm(0, _setup(d), None)
    return run


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("ratio, armed", [(1.0, True), (0.8, True), (1.25, True), (0.79, False), (1.26, False),
                                          (math.nan, False), (0.0, False)])
def test_hook_arms_only_inside_the_band(monkeypatch, d, ratio, armed):
    run = _arm(monkeypatch, _recipe(), ratio, d)
    if armed:
        assert dict(run.funnel) == {"ARMED": 1} and len(run.cands) == 1 and run.events[0]["kind"] == "ARMED"
    else:
        assert dict(run.funnel) == {VOL_REGIME: 1} and run.cands == [] and run.events == []
    off = _arm(monkeypatch, _recipe(band=None), ratio, d)               # control: without the key it arms
    assert dict(off.funnel) == {"ARMED": 1}
    cd = off.cands[0]
    if armed:
        assert (run.cands[0].limit, run.cands[0].sl, run.cands[0].tp1, run.cands[0].tp2) == \
            (cd.limit, cd.sl, cd.tp1, cd.tp2)
        assert run.events == off.events


def test_unset_regime_is_never_checked(monkeypatch):
    calls = []
    monkeypatch.setattr(core, "vol_regime", lambda *a: calls.append(a))
    run = _arm(monkeypatch, _recipe(band=None), math.nan)
    assert dict(run.funnel) == {"ARMED": 1} and calls == [] and core._Run.regime is None


def test_hook_reads_at_the_arming_bar_close(monkeypatch):
    seen = []
    real = core.vol_regime

    def spy(cfg, ratio, close, t_close):
        seen.append(t_close)
        return real(cfg, ratio, close, t_close)

    monkeypatch.setattr(core, "vol_regime", spy)
    run = _arm(monkeypatch, _recipe(), 1.0)
    assert dict(run.funnel) == {"ARMED": 1} and seen == [ARM_T + M15]


def test_a_regime_veto_never_reaches_kronos(monkeypatch):
    recipe = _recipe(kronos=dict(KRONOS))
    calls = []
    check = KronosFilter.check

    def spy(self, at_ms, d):
        calls.append((at_ms, d))
        return check(self, at_ms, d)

    monkeypatch.setattr(KronosFilter, "check", spy)
    fake = _Fake()
    kf = KronosFilter(Kronos(**KRONOS), _hourly(), "SOLUSDT", fake)
    run = _arm(monkeypatch, recipe, 2.0, kronos=kf)
    assert dict(run.funnel) == {VOL_REGIME: 1} and run.funnel["ARMED"] == 0 and calls == [] and fake.calls == []
    ok = _arm(monkeypatch, recipe, 1.0, kronos=kf)                     # control: inside the band the model is asked
    assert dict(ok.funnel) == {"ARMED": 1} and calls == [(ARM_T + M15, 1)] and len(fake.calls) == 1


def test_earlier_vetoes_still_come_first(monkeypatch):
    run = _arm(monkeypatch, _recipe(max_rr=2.0), 2.0, levels=[102.5])                   # TP1 2.5 R > max_rr 2
    assert dict(run.funnel) == {RR_GT_MAX: 1}
    run = _arm(monkeypatch, _recipe(min_risk_pct=1.5), 2.0)                              # risk 1 % < 1.5 %
    assert dict(run.funnel) == {"RISK_LT_MIN": 1}
    full = [Cand(1, k, 100.0, 99.0, 101.8, 103.0, 0, "x") for k in range(6)]          # max_pending 6
    run = _run(monkeypatch, _recipe(), [[101.8, 103.0]], 2.0, cands=full)
    run.arm(0, _setup(), None)
    assert dict(run.funnel) == {"DUP_OR_CAP": 1} and len(run.cands) == 6
    run = _arm(monkeypatch, _recipe(), 2.0, levels=[101.2])                              # 1.2 R < min_rr 1.5
    assert dict(run.funnel) == {"RR_LT_MIN": 1}


def test_a_vetoed_setup_takes_no_slot(monkeypatch):
    rec = _recipe(max_pending=1)
    pools = [[101.8, 103.0], [101.8, 103.0]]
    run = _run(monkeypatch, rec, pools, 2.0)
    run.arm(0, _setup(key=7), None)                                 # vetoed
    run.regime = (rec.filters.atr_regime, *_ratio_at_arm(1.0))
    run.arm(0, _setup(key=8), None)                                 # the only slot is free
    assert dict(run.funnel) == {VOL_REGIME: 1, "ARMED": 1} and [cd.trig_t for cd in run.cands] == [8]
    off = _run(monkeypatch, rec, pools, 1.0)                        # control: an armed first setup takes the slot
    off.arm(0, _setup(key=7), None)
    off.arm(0, _setup(key=8), None)
    assert dict(off.funnel) == {"ARMED": 1, "DUP_OR_CAP": 1} and [cd.trig_t for cd in off.cands] == [7]


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _extend(df, n=200, seed=0):
    """``df`` with n synthetic bars (seeded random walk ending at its first open) prepended on the same grid."""
    tf_ms = int(df.index[1] - df.index[0])
    pre = _bars(n, int(df.index[0]) - n * tf_ms, rng=np.random.default_rng(seed))
    pre = pre * (float(df["open"].iloc[0]) / float(pre["close"].iloc[-1]))
    pre.index = pd.Index(int(df.index[0]) - (n - np.arange(n, dtype=np.int64)) * tf_ms, name=df.index.name)
    return pd.concat([pre[df.columns], df])


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


NEUTRAL_CASES = [("wick_4h", "4h", "15m"), ("sweep_1h", "1h", "15m"), ("sweep_1h", "4h", "5m"),
                 ("pin_fvg_touch", "1h", "5m"), ("gen/e2-i3-comparator-2", "1h", "5m")]


@pytest.mark.parametrize("name, tf, entry_tf", NEUTRAL_CASES)
def test_neutral_band_runs_as_without_the_block(name, tf, entry_tf):
    """>= 514 tf bars before the first entry bar (the 4h fixture is extended back by 200 synthetic bars): with the
    band [1e-9, 1e9] trades, funnel and events equal the run without the block, VOL_REGIME = 0."""
    base = load_recipe(_path(name))
    on = parse_recipe(_with(_path(name), {"tf": tf, "len": 14, "median_len": 500, "lo": 1e-9, "hi": 1e9}))
    armed = 0
    for symbol in SYMBOLS:
        data = _data(on, entry_tf, symbol)
        if "4h" in data:
            data["4h"] = _extend(data["4h"])
        t_first = int(data[entry_tf].index[0])
        assert (data[tf].index + TF_MS[tf] <= t_first).sum() >= 514
        cfg = RunConfig(entry_tf=entry_tf)
        a, b = run_symbol(base, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
        assert b.funnel.get(VOL_REGIME, 0) == 0
        assert [_key(x) for x in a.trades] == [_key(x) for x in b.trades] and a.funnel == b.funnel
        assert a.events == b.events
        armed += a.funnel.get("ARMED", 0)
    assert armed > 0


def _brute_decisions(cfg, df, t_closes):
    r = _brute(df, cfg.len, cfg.median_len)
    ks = np.searchsorted(df.index.to_numpy(np.int64) + TF_MS[cfg.tf], np.asarray(t_closes, dtype=np.int64),
                         side="right") - 1
    return [None if k >= 0 and cfg.lo <= r[k] <= cfg.hi else VOL_REGIME for k in ks]


def _spy(monkeypatch):
    log = []
    real = core.vol_regime

    def spy(cfg, ratio, close, t_close):
        out = real(cfg, ratio, close, t_close)
        log.append((int(t_close), out))
        return out

    monkeypatch.setattr(core, "vol_regime", spy)
    return log


ENGINE_CASES = [("gen/e2-i6-s3-regime-1", None, "15m"), ("gen/e2-i6-s3-regime-1", None, "5m"),
                ("sweep_1h", {"tf": "1h", "len": 14, "median_len": 500, "lo": 0.8, "hi": 1.25}, "15m"),
                ("sweep_1h", {"tf": "4h", "len": 14, "median_len": 50, "lo": 0.8, "hi": 1.25}, "5m")]


def _engine_recipe(name, block):
    path = _path(name)
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    return load_recipe(path) if block is None else parse_recipe(_with(path, block))


@pytest.mark.parametrize("name, block, entry_tf", ENGINE_CASES)
def test_every_check_decides_by_the_band_at_the_arming_bar(monkeypatch, name, block, entry_tf):
    """Each regime check of a run is the band test of the ratio (by the definition) of the last tf bar closed by an
    entry bar's close; VOL_REGIME counts the vetoes, ARMED the passes (no Kronos), and each ARMED event is read at its
    own bar's close (the CHoCH bar for sweep_1h)."""
    rec = _engine_recipe(name, block)
    cfg, a = RunConfig(entry_tf=entry_tf), rec.filters.atr_regime
    seen, log = Counter(), _spy(monkeypatch)
    for symbol in SYMBOLS:
        log.clear()
        data = _data(rec, entry_tf, symbol)
        res = run_symbol(rec, cfg, data, symbol)
        opens = set(data[entry_tf].index.tolist())
        assert all(tc - TF_MS[entry_tf] in opens for tc, _ in log)
        assert [out for _, out in log] == _brute_decisions(a, data[a.tf], [tc for tc, _ in log])
        assert res.funnel.get(VOL_REGIME, 0) == sum(out == VOL_REGIME for _, out in log)
        assert res.funnel.get("ARMED", 0) == sum(out is None for _, out in log)
        assert [e["t"] + TF_MS[entry_tf] for e in res.events if e["kind"] == "ARMED"] == \
            [tc for tc, out in log if out is None]
        seen.update(out for _, out in log)
    assert seen[VOL_REGIME] > 0 and seen[None] > 0, seen


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per configuration and fixture
LOOKAHEAD = [("4h", "15m", 500, 0.8, 1.25), ("4h", "15m", 50, 0.8, 1.25), ("1h", "5m", 500, 0.5, 0.8),
             ("1h", "15m", 500, 0.8, 1.25)]


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(marked, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``marked`` (and the bar before each), the rest an even
    grid from 10 %."""
    picks = set()
    for j in np.linspace(0, len(marked) - 1, min(CUTS // 4, len(marked))).astype(int):
        picks |= {marked[j], marked[j] - 1}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(c for c in cuts if 0 <= c < n)


def _decisions(cfg, df, t, entry_ms, idx):
    ratio, close = regime_ratio(df, cfg.len, cfg.median_len), df.index.to_numpy(np.int64) + TF_MS[cfg.tf]
    return [vol_regime(cfg, ratio, close, int(t[i]) + entry_ms) for i in idx]


@pytest.mark.parametrize("tf, entry_tf, median_len, lo, hi", LOOKAHEAD)
def test_decisions_do_not_depend_on_later_bars(tf, entry_tf, median_len, lo, hi):
    """Cuts on the entry bars where the decision flips (and the bar before each) and a grid: the decision of every
    entry bar up to the cut (the last 400 bars before it and every 25th earlier one) is the full data's."""
    cfg = AtrRegime(tf=tf, len=14, median_len=median_len, lo=lo, hi=hi)
    entry_ms = TF_MS[entry_tf]
    for symbol in SYMBOLS:
        data = {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in (entry_tf, tf)}
        t = data[entry_tf].index.to_numpy(np.int64)
        full = _decisions(cfg, data[tf], t, entry_ms, range(len(t)))
        assert {None, VOL_REGIME} <= set(full), symbol
        flips = [i for i in range(1, len(t)) if full[i] != full[i - 1]]
        cuts = _cut_bars(flips, len(t))
        assert len(cuts) >= 20 and any(c in flips for c in cuts), symbol
        for k in cuts:
            idx = sorted({*range(max(0, k - 400), k + 1), *range(0, k + 1, 25)})
            part = _decisions(cfg, _truncate(data, int(t[k]) + entry_ms)[tf], t, entry_ms, idx)
            assert part == [full[i] for i in idx], (symbol, k)


ENGINE_LOOKAHEAD = [("gen/e2-i6-s3-regime-1", None, "15m"),
                    ("sweep_1h", {"tf": "1h", "len": 14, "median_len": 500, "lo": 0.8, "hi": 1.25}, "15m")]


@pytest.mark.parametrize("name, block, entry_tf", ENGINE_LOOKAHEAD)
def test_engine_decisions_and_trades_do_not_depend_on_later_bars(monkeypatch, name, block, entry_tf):
    """Both fixtures, cuts on the regime-check bars (and the bar before each) and a grid: the checks up to the cut,
    the limits armed by it and the trades closed before it are those of the full run."""
    rec = _engine_recipe(name, block)
    cfg, entry_ms = RunConfig(entry_tf=entry_tf), TF_MS[entry_tf]
    n_cuts, kinds, log = 0, Counter(), _spy(monkeypatch)
    for symbol in SYMBOLS:
        data = _data(rec, entry_tf, symbol)
        t = data[entry_tf].index.to_numpy(np.int64)
        log.clear()
        res = run_symbol(rec, cfg, data, symbol)
        full_log, armed = list(log), [e for e in res.events if e["kind"] == "ARMED"]
        full = [_key(x) for x in res.trades]
        checked = sorted({int(np.searchsorted(t, tc - entry_ms)) for tc, _ in full_log})
        for k in _cut_bars(checked, len(t)):
            cut = int(t[k]) + entry_ms
            log.clear()
            part = run_symbol(rec, cfg, _truncate(data, cut), symbol)
            want = [x for x in full_log if x[0] <= cut]
            assert log == want, (symbol, k)
            assert [e for e in part.events if e["kind"] == "ARMED"] == [e for e in armed if e["t"] <= t[k]]
            assert [x for x in [_key(x) for x in part.trades] if x[2] < t[k]] == [x for x in full if x[2] < t[k]]
            kinds.update(out for tc, out in want if tc == cut)
            n_cuts += 1
    assert n_cuts >= 20 and kinds[VOL_REGIME] > 0 and kinds[None] > 0, (n_cuts, kinds)


# ---- the paper runner's warm-up ------------------------------------------------------------------------------------

NOW = 1767225600000 + 17 * H + 7 * 60_000             # 2026-01-01 17:07 UTC


def test_paper_window_covers_the_regime_warm_up():
    rec = parse_recipe(_with(_path("wick_4h"), BLOCK))
    cut, bounds = paper.window(rec, "15m", NOW)
    start = cut - paper.WINDOW_DAYS * DAY
    assert bounds["4h"] == (start - 86 * DAY, cut)                  # ceil((14 + 500 + 1) x 4 h / 1 d) = 86 days
    assert start - bounds["4h"][0] >= (14 + 500 + 1) * H4
    assert {iv: lo for iv, (lo, _) in bounds.items() if iv != "4h"} == \
        {iv: start - paper.WARMUP_DAYS[iv] * DAY for iv in ("15m", "1d")}
    base_cut, base = paper.window(load_recipe(_path("wick_4h")), "15m", NOW)
    assert base_cut == cut and base["4h"] == (start - paper.WARMUP_DAYS["4h"] * DAY, cut)
    pin = parse_recipe(_with(BASES["e2-i6-s3-regime-2"], REQUEST["e2-i6-s3-regime-2"]))
    _, b = paper.window(pin, "5m", NOW)
    _, b0 = paper.window(load_recipe(BASES["e2-i6-s3-regime-2"]), "5m", NOW)
    assert b == b0                                                  # 60 days of 1h bars already cover 515
    _, b = paper.window(parse_recipe(_with(_path("wick_4h"), {**BLOCK, "median_len": 50})), "15m", NOW)
    assert b == base


@pytest.mark.parametrize("offset", [0, M15, H, 3 * H + 45 * 60_000, 2 * H4 - M15])
def test_paper_window_defines_the_ratio_from_the_first_scored_bar(offset):
    """A 4h series long enough: the window's 4h bars give a defined ratio at the first scored entry bar (the
    30-day window start), whatever the window start's offset inside a 4h bar; 60 days alone would not."""
    rec = parse_recipe(_with(_path("wick_4h"), {**BLOCK, "lo": 1e-9, "hi": 1e9}))
    a = rec.filters.atr_regime
    series = _bars(1200, T0, rng=np.random.default_rng(5))
    now = T0 + 1100 * H4 + offset
    cut, bounds = paper.window(rec, "15m", now)
    start = cut - paper.WINDOW_DAYS * DAY
    for lo, want in ((bounds["4h"][0], None), (start - paper.WARMUP_DAYS["4h"] * DAY, VOL_REGIME)):
        df = series[(series.index >= lo) & (series.index + H4 <= cut)]
        ratio, close = regime_ratio(df, a.len, a.median_len), df.index.to_numpy(np.int64) + H4
        assert vol_regime(a, ratio, close, start + M15) == want, (offset, lo)
