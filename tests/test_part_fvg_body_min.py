"""Part ``entry.fvg_body_min`` (H-e1-i4-5m-1): entry-zone quality for ``entry.zone`` 'pre_choch_fvg'.

At arming (``_Run.arm`` -> ``u2algo.parts.entry.find_zone`` on the CHoCH bar i) the FVG is picked exactly as before
(``pick_fvg``: the latest unmitigated same-direction entry-TF FVG detected between the setup anchor and the CHoCH
break); its middle candle m (``fvg_list`` element [5]; known at m + 1 <= break bar <= i, so closed) must have
high - low > 0 and |close - open| >= fvg_body_min * (high - low) (direction-agnostic), else the setup is skipped at the
zone lookup under ``FVG_BODY_LT_MIN`` (no fallback to an older FVG; a passing zone is unchanged). Unset (absent or
null) it is off and left out of ``recipe_hash``; set, it needs 0 < v <= 1 and entry.zone 'pre_choch_fvg'."""
import copy
import math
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
from u2algo.legacy.ict_pin_fvg_eval import pick_fvg
from u2algo.legacy.ict_sweep_eval import Brk
from u2algo.parts import entry as entry_part
from u2algo.parts.entry import FVG_BODY_LT_MIN, Zone, find_zone
from u2algo.parts.trigger import Setup
from u2algo.recipe import Entry, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
PINNED_HASHES = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
                 "pin_fvg_ce": "afa1e4be0f4b"}           # before this part existed (tests/test_recipe.py)
GEN_HASHES = {                                          # recipe_hash of every committed gen recipe before this part
    "e1-i1-c2-fvg-ob-1": "6257b5250826", "e1-i1-c2-fvg-ob-2": "1280269ec1f5", "e1-i1-e1-sizing-1": "418cd18c0cb2",
    "e1-i1-e1-sizing-2": "a002af099332", "e1-i1-s2-levels-1": "1e6e43e4edee", "e1-i1-s2-levels-2": "2068b611c311",
    "e1-i2-c1-patterns-1": "e7366c9d4b6f", "e1-i2-c1-patterns-2": "9e70df3a2882",
    "e1-i2-comparator-1": "91285028e8f5", "e1-i2-comparator-2": "91285028e8f5",
    "e1-i2-e1-sizing-1": "b08932acb30f", "e1-i2-e1-sizing-2": "39b39faeef6a", "e1-i2-s2-levels-1": "75f9a3661029",
    "e1-i3-comparator-3": "7fcda03c9d18", "e1-i3-e1-sizing-1": "d0d81dde2b26", "e1-i3-e1-sizing-2": "779e29e41139",
    "e1-i3-e2-trade-mgmt-1": "65fe21c4b30d", "e1-i3-e2-trade-mgmt-2": "1ed166e16070",
    "e1-i3-s1-structure-1": "504890bcbd21", "e1-i3-s1-structure-2": "eebdca1dff10"}
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
# the request's two challengers = their bases + entry.fvg_body_min 0.6, at the hypothesis TF
BASES = {"e1-i4-c2-fvg-ob-1": ROOT / "recipes" / "gen" / "e1-i2-e1-sizing-2.yaml",
         "e1-i4-c2-fvg-ob-2": ROOT / "recipes" / "gen" / "e1-i3-comparator-3.yaml"}
TF = "5m"
M5 = TF_MS["5m"]
T0 = 1756684800000


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    raw["entry"]["fvg_body_min"] = value
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_fvg_body_min_loads_from_the_entry_block():
    r = parse_recipe(_with(_path("pin_fvg_touch"), 0.6))
    assert r.entry == Entry(zone="pre_choch_fvg", price="touch", fvg_body_min=0.6)
    one = parse_recipe(_with(_path("pin_fvg_ce"), 1)).entry.fvg_body_min
    assert one == 1.0 and isinstance(one, float)                                   # an integer is a number


def test_fvg_body_min_is_the_last_entry_field_and_defaults_to_off():
    assert Entry(zone="pre_choch_fvg", price="touch").fvg_body_min is None
    assert Entry("pre_choch_fvg", "ce", 0.6).fvg_body_min == 0.6


@pytest.mark.parametrize("name", RECIPES)
def test_unset_fvg_body_min_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.entry.fvg_body_min is None and null.entry.fvg_body_min is None
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == [] and absent.entry == null.entry


@pytest.mark.parametrize("name", sorted(GEN_HASHES))
def test_generated_recipe_hashes_are_unchanged(name):
    path = ROOT / "recipes" / "gen" / f"{name}.yaml"
    assert recipe_hash(load_recipe(path)) == recipe_hash(parse_recipe(_with(path, None))) == GEN_HASHES[name]


@pytest.mark.parametrize("path", [_path("pin_fvg_touch"), _path("pin_fvg_ce"), *BASES.values()])
def test_set_fvg_body_min_is_logic_for_the_hash_and_the_diff(path):
    base, r = load_recipe(path), parse_recipe(_with(path, 0.6))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("entry.fvg_body_min", None, 0.6)]
    assert diff_recipes(r, base) == [("entry.fvg_body_min", 0.6, None)]
    assert recipe_hash(parse_recipe(_with(path, 0.7))) != recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(path, 0.6))) == recipe_hash(r)


@pytest.mark.parametrize("bad", [0, 0.0, -0.1, -1, 1.2, 1.0000001, 2])
def test_fvg_body_min_outside_zero_one_rejected(bad):
    with pytest.raises(ValueError, match=r"entry\.fvg_body_min: must be in \(0, 1\]"):
        parse_recipe(_with(_path("pin_fvg_touch"), bad))


@pytest.mark.parametrize("ok", [1, 1.0, 1e-9, 0.6])
def test_fvg_body_min_inside_zero_one_accepted(ok):
    assert parse_recipe(_with(_path("pin_fvg_touch"), ok)).entry.fvg_body_min == ok


@pytest.mark.parametrize("bad", ["0.6", "x", True, False, [0.6], {"v": 0.6}])
def test_non_number_fvg_body_min_rejected(bad):
    with pytest.raises(ValueError, match=r"entry\.fvg_body_min: expected a number"):
        parse_recipe(_with(_path("pin_fvg_touch"), bad))


@pytest.mark.parametrize("name, zone", [("wick_4h", "break_window_ob_bb"), ("sweep_1h", "choch_ob")])
def test_fvg_body_min_needs_the_pre_choch_fvg_zone(name, zone):
    assert load_recipe(_path(name)).entry.zone == zone
    with pytest.raises(ValueError, match=r"entry\.fvg_body_min: needs entry\.zone 'pre_choch_fvg'"):
        parse_recipe(_with(_path(name), 0.6))
    assert parse_recipe(_with(_path(name), None)).entry.fvg_body_min is None       # null is allowed with any zone


def test_invalid_fvg_body_min_is_listed_with_the_other_errors():
    raw = _with(_path("pin_fvg_touch"), "x")
    raw["entry"]["price"] = "half"
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "entry.fvg_body_min" in str(e.value) and "entry.price" in str(e.value)
    raw = _with(_path("sweep_1h"), 1.5)                  # out of range and the wrong zone: both listed
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "must be in (0, 1]" in str(e.value) and "needs entry.zone 'pre_choch_fvg'" in str(e.value)


def test_the_other_entry_keys_stay_required_and_unknown_keys_rejected():
    raw = _with(_path("pin_fvg_touch"), 0.6)
    del raw["entry"]["price"]
    with pytest.raises(ValueError, match=r"entry\.price: missing key"):
        parse_recipe(raw)
    raw = _with(_path("pin_fvg_touch"), 0.6)
    raw["entry"]["fvg_body"] = 0.6
    with pytest.raises(ValueError, match=r"entry\.fvg_body: unknown key"):
        parse_recipe(raw)


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_fvg_body_min(name, capsys):
    path = ROOT / "recipes" / "gen" / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    base = load_recipe(BASES[name])
    assert diff_recipes(base, load_recipe(path)) == [("entry.fvg_body_min", None, 0.6), ("name", base.name, name)]
    capsys.readouterr()
    assert main(["diff", str(BASES[name]), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["entry.fvg_body_min: null -> 0.6",
                                                        f'name: "{base.name}" -> "{name}"']


def test_cli_diff_lists_fvg_body_min(tmp_path, capsys):
    p = tmp_path / "pin_fvg_touch.yaml"
    p.write_text(yaml.safe_dump(_with(_path("pin_fvg_touch"), 0.6), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("pin_fvg_touch")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["entry.fvg_body_min: null -> 0.6"]


# ---- the part (find_zone on a stub entry chart) --------------------------------------------------------------------

N = 10
T = T0 + np.arange(N, dtype=np.int64) * M5
S_I, BRK_I, ARM_I = 1, 6, 8          # setup anchor bar, CHoCH break bar, arming bar
BULL_ZONE = (104.0, 101.0)           # bull FVG (top, bot); touch limit = top
BEAR_ZONE = (105.0, 102.0)           # bear FVG (top, bot); touch limit = bot


def _fvg(d, m, top, bot, mit=N):
    """An ``fvg_list`` element: (known_i, dir, top, bot, mit_i, idx) with middle candle ``m`` (known at m + 1)."""
    return (m + 1, d, top, bot, mit, m)


def _chart(fvgs, mids, close=100.0):
    """Stub entry chart: N flat bars (o = h = l = c = 100), ``mids`` = {bar: (open, close, high, low)}, the arming
    bar's close ``close``, ``fvgs`` its fvg_list."""
    o, h, l, c = (np.full(N, 100.0) for _ in range(4))
    for m, (oo, cc, hh, ll) in mids.items():
        o[m], c[m], h[m], l[m] = oo, cc, hh, ll
    c[ARM_I] = close
    return SimpleNamespace(t=T, o=o, h=h, l=l, c=c, atr14=np.full(N, 1.0), fvg_list=list(fvgs))


def _setup(d, ext=math.nan):
    return Setup(dir=d, key=7, ext=ext, anchor_t=int(T[S_I]), reg_i=0, act_i=0, win_i=0)


def _brk(d):
    return Brk(BRK_I, int(T[BRK_I]), d, True, None)


def _zone(v, ch, d, price="touch"):
    return find_zone(Entry("pre_choch_fvg", price, v), ch, ARM_I, _setup(d), _brk(d))


def _bull(mid, m=3):
    return _chart([_fvg(1, m, *BULL_ZONE)], {m: mid})


def _bear(mid, m=3):
    return _chart([_fvg(-1, m, *BEAR_ZONE)], {m: mid})


@pytest.mark.parametrize("price, px", [("touch", 104.0), ("ce", 102.5)])
def test_bull_strong_middle_candle_keeps_the_zone(price, px):
    ch = _bull((100.0, 106.0, 107.0, 99.0))                       # body 6, range 8
    on, off = _zone(0.6, ch, 1, price), _zone(None, ch, 1, price)
    assert on == off == Zone(104.0, 101.0, px)


@pytest.mark.parametrize("price", ["touch", "ce"])
def test_bull_weak_middle_candle_gives_no_zone(price):
    ch = _bull((100.0, 104.0, 107.0, 99.0))                       # body 4, range 8
    assert _zone(0.6, ch, 1, price) is None
    assert _zone(None, ch, 1, price) is not None and _zone(0.5, ch, 1, price) is not None


@pytest.mark.parametrize("price, px", [("touch", 102.0), ("ce", 103.5)])
def test_bear_strong_middle_candle_keeps_the_zone(price, px):
    ch = _bear((106.0, 100.0, 107.0, 99.0))                       # |body| 6, range 8: direction-agnostic
    assert _zone(0.6, ch, -1, price) == _zone(None, ch, -1, price) == Zone(105.0, 102.0, px)


def test_bear_weak_middle_candle_gives_no_zone():
    ch = _bear((104.0, 100.0, 107.0, 99.0))                       # |body| 4, range 8
    assert _zone(0.6, ch, -1) is None and _zone(None, ch, -1) == Zone(105.0, 102.0, 102.0)


@pytest.mark.parametrize("d", [1, -1])
def test_body_against_the_fvg_direction_counts_by_its_size(d):
    up, down = (100.0, 106.0, 107.0, 99.0), (106.0, 100.0, 107.0, 99.0)
    ch = _bull(down) if d == 1 else _bear(up)                     # an opposite-colour middle candle (stub only)
    assert _zone(0.6, ch, d) == _zone(None, ch, d) is not None


def test_body_equal_to_the_threshold_qualifies():
    assert _zone(0.6, _bull((100.0, 106.0, 110.0, 100.0)), 1) == Zone(104.0, 101.0, 104.0)   # 6 = 0.6 x 10
    assert _zone(0.6, _bear((106.0, 100.0, 110.0, 100.0)), -1) == Zone(105.0, 102.0, 102.0)
    assert _zone(0.6, _bull((100.0, 105.99, 110.0, 100.0)), 1) is None                     # just below
    assert _zone(1.0, _bull((100.0, 110.0, 110.0, 100.0)), 1) == Zone(104.0, 101.0, 104.0)   # full-body candle


@pytest.mark.parametrize("v", [0.6, 1e-9, 1.0])
def test_zero_range_middle_candle_never_qualifies(v):
    for ch, d in ((_bull((100.0, 100.0, 100.0, 100.0)), 1), (_bear((100.0, 100.0, 100.0, 100.0)), -1)):
        assert _zone(v, ch, d) is None and _zone(None, ch, d) is not None


def test_pick_then_check_never_falls_back_to_an_older_fvg():
    older, latest = _fvg(1, 2, 103.0, 100.5), _fvg(1, 4, *BULL_ZONE)
    weak_latest = _chart([older, latest], {2: (100.0, 108.0, 110.0, 100.0),          # ratio 0.8
                                           4: (100.0, 105.0, 110.0, 100.0)})         # ratio 0.5
    assert _zone(0.6, weak_latest, 1) is None
    assert _zone(None, weak_latest, 1) == Zone(104.0, 101.0, 104.0)                    # today: the latest
    strong_latest = _chart([older, latest], {2: (100.0, 105.0, 110.0, 100.0), 4: (100.0, 108.0, 110.0, 100.0)})
    assert _zone(0.6, strong_latest, 1) == Zone(104.0, 101.0, 104.0)


def test_the_check_reads_the_picked_fvg_only():
    """FVGs pick_fvg skips (detected after the break, opposite direction, mitigated by bar i) do not take part."""
    strong, weak = (100.0, 108.0, 110.0, 100.0), (100.0, 105.0, 110.0, 100.0)
    after_break = _chart([_fvg(1, 3, *BULL_ZONE), _fvg(1, BRK_I, 106.0, 105.0)], {3: weak, BRK_I: strong})
    assert _zone(0.6, after_break, 1) is None and _zone(None, after_break, 1) == Zone(104.0, 101.0, 104.0)
    opposite = _chart([_fvg(1, 3, *BULL_ZONE), _fvg(-1, 4, 103.0, 102.0)], {3: weak, 4: strong})
    assert _zone(0.6, opposite, 1) is None
    mitigated = _chart([_fvg(1, 2, 103.0, 100.5), _fvg(1, 4, *BULL_ZONE, mit=ARM_I)], {2: strong, 4: weak})
    assert _zone(0.6, mitigated, 1) == _zone(None, mitigated, 1) == Zone(103.0, 100.5, 103.0)


def test_first_possible_middle_candle_is_read():
    """Warm-up: the earliest FVG a chart can have (middle candle 1, known at bar 2)."""
    ch = _bull((100.0, 106.0, 107.0, 99.0), m=1)
    assert _zone(0.6, ch, 1) == Zone(104.0, 101.0, 104.0)
    assert _zone(0.6, _bull((100.0, 104.0, 107.0, 99.0), m=1), 1) is None


def test_no_fvg_gives_no_zone_with_or_without_the_key():
    ch = _chart([], {})
    assert _zone(0.6, ch, 1) is None and _zone(None, ch, 1) is None


# ---- the engine hook (_Run.arm on a stub run with the real find_zone) ----------------------------------------------

class _Targets:
    """TP stub: a 3R / 5R target pair; counts its calls."""

    def __init__(self):
        self.calls = 0

    def pick(self, i, d, px, risk, cl, rng=None):          # rng: the setup's prior-day range (unused)
        self.calls += 1
        return px + d * 3 * risk, px + d * 5 * risk, ""


def _arm(v, ch, d, name="pin_fvg_touch"):
    """Arm a ``d`` setup (extreme 98 long / 108 short) on bar ARM_I of ``ch`` with ``name`` + fvg_body_min ``v``."""
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = parse_recipe(_with(_path(name), v)), "through", M5, None
    run.ch, run.funnel, run.cands, run.pending, run.targets, run.events = ch, Counter(), [], [], _Targets(), []
    run.arm(ARM_I, _setup(d, 98.0 if d == 1 else 108.0), _brk(d))
    return run


def _bull_arm(mid):
    return _chart([_fvg(1, 3, *BULL_ZONE)], {3: mid}, close=108.0)


def _bear_arm(mid):
    return _chart([_fvg(-1, 3, *BEAR_ZONE)], {3: mid}, close=98.0)


@pytest.mark.parametrize("ch, d", [(_bull_arm((100.0, 106.0, 107.0, 99.0)), 1),
                                   (_bear_arm((106.0, 100.0, 107.0, 99.0)), -1)])
def test_strong_fvg_arms_as_without_the_key(ch, d):
    on, off = _arm(0.6, ch, d), _arm(None, ch, d)
    assert dict(on.funnel) == dict(off.funnel) == {"ARMED": 1}
    assert on.events == off.events and on.cands == off.cands
    assert on.events[0]["limit"] == (104.0 if d == 1 else 102.0)


@pytest.mark.parametrize("ch, d", [(_bull_arm((100.0, 104.0, 107.0, 99.0)), 1),
                                   (_bear_arm((104.0, 100.0, 107.0, 99.0)), -1),
                                   (_bull_arm((100.0, 100.0, 100.0, 100.0)), 1)])
def test_weak_fvg_counts_fvg_body_lt_min_not_no_fvg(ch, d):
    run = _arm(0.6, ch, d)
    assert dict(run.funnel) == {FVG_BODY_LT_MIN: 1} and run.funnel["NO_FVG"] == 0
    assert run.events == [] and run.cands == [] and run.targets.calls == 0
    assert dict(_arm(None, ch, d).funnel) == {"ARMED": 1}


@pytest.mark.parametrize("v", [0.6, None])
def test_no_fvg_still_counts_no_fvg(v):
    run = _arm(v, _chart([], {}, close=108.0), 1)
    assert dict(run.funnel) == {"NO_FVG": 1} and run.events == []


def test_other_zones_keep_their_miss_keys():
    ob_less = _chart([], {}, close=108.0)                         # sweep_1h: choch_ob with no OB on the break
    assert dict(_arm(None, ob_less, 1, "sweep_1h").funnel) == {"NO_OB": 1}


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def _body_ok(ch, m, v):
    rng = ch.h[m] - ch.l[m]
    return bool(rng > 0 and abs(ch.c[m] - ch.o[m]) >= v * rng)


def _spy_run(monkeypatch, rec, cfg, data, symbol, v):
    """``run_symbol`` and, per ``_Run.arm`` call: (arming bar, dir, setup key, find_zone output, funnel key, middle
    candle of the FVG ``pick_fvg`` picks (None if none), its body >= v x range)."""
    log, seen = [], {}
    with monkeypatch.context() as mp:
        arm, find = core._Run.arm, entry_part.find_zone

        def arm_spy(self, i, s, brk):
            before = dict(self.funnel)
            seen.clear()
            arm(self, i, s, brk)
            [key] = [k for k, v in self.funnel.items() if v != before.get(k, 0)]
            f = pick_fvg(self.ch.fvg_list, s.dir, int(np.searchsorted(self.ch.t, s.anchor_t, side="left")), brk.idx, i)
            m = None if f is None else f[5]
            log.append((i, s.dir, s.key, seen.get("zone"), key, m, None if m is None else _body_ok(self.ch, m, v)))

        def find_spy(cfg_, ch, i, s, brk):
            seen["zone"] = z = find(cfg_, ch, i, s, brk)
            return z

        mp.setattr(core._Run, "arm", arm_spy)
        mp.setattr(entry_part, "find_zone", find_spy)
        res = run_symbol(rec, cfg, data, symbol)
    return res, log


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(BASES["e1-i4-c2-fvg-ob-1"], 0.6))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, TF, "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf=TF), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {} and res.events == []


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("path, tf", [*((_path(n), LEGACY_TF[n]) for n in RECIPES), *((p, TF) for p in BASES.values())])
def test_null_fvg_body_min_runs_as_the_recipe_without_the_key(path, tf, symbol):
    base, off = load_recipe(path), parse_recipe(_with(path, None))
    cfg = RunConfig(entry_tf=tf, costs="flat", fill_rule="touch")
    data = _data(base, tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades]
    assert a.funnel == b.funnel and a.events == b.events and FVG_BODY_LT_MIN not in b.funnel


POST_ZONE = ("SL_INVALID", "RISK_LT_MIN", "NO_PULLBACK", "CAP", "RR_LT_MIN", "NO_TARGET", "ARMED")


# ob-2's base (bias_1d) has no middle candle below 0.6 on the fixtures: 0.8 exercises its veto path
@pytest.mark.parametrize("name, v", [("e1-i4-c2-fvg-ob-1", 0.6), ("e1-i4-c2-fvg-ob-1", 0.8),
                                     ("e1-i4-c2-fvg-ob-2", 0.8)])
def test_the_body_check_only_moves_zones_to_fvg_body_lt_min(monkeypatch, name, v):
    """The steps before the zone lookup and NO_FVG ('no FVG picked') are unchanged, so NO_FVG(with) == NO_FVG(without)
    and the vetoes come out of the keys after the zone lookup: FVG_BODY_LT_MIN(with) + post-zone(with) ==
    post-zone(without). (The request's NO_FVG(with) + FVG_BODY_LT_MIN(with) == NO_FVG(without) holds only when nothing
    is vetoed.) Every arming decision keeps today's zone when its picked FVG qualifies, else is FVG_BODY_LT_MIN."""
    base, on = load_recipe(BASES[name]), parse_recipe(_with(BASES[name], v))
    cfg = RunConfig(entry_tf=TF)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(base, TF, symbol)
        (a, la), (b, lb) = (_spy_run(monkeypatch, r, cfg, data, symbol, v) for r in (base, on))
        fa, fb = a.funnel, b.funnel
        assert FVG_BODY_LT_MIN not in fa
        assert fb.get("NO_FVG", 0) == fa.get("NO_FVG", 0), symbol
        post_a, post_b = (sum(f.get(k, 0) for k in POST_ZONE) for f in (fa, fb))
        assert fb.get(FVG_BODY_LT_MIN, 0) + post_b == post_a, symbol
        for k in ("SEEN", "BIAS_UNDEF", "COUNTER_BIAS", "REPLACED", "NO_15M_FVG", "DISP_TAKEN", "PENDING_BIAS_FLIP",
                  "TAKEN", "CHOCH_TIMEOUT"):
            assert fb.get(k, 0) == fa.get(k, 0), (symbol, k)
        assert [d[:3] + d[5:] for d in la] == [d[:3] + d[5:] for d in lb], symbol       # the same arm calls and picks
        for (*_, z0, k0, m, ok), (*_, z1, k1, _m, _ok) in zip(la, lb):
            if m is None:
                assert z0 is None and z1 is None and k0 == k1 == "NO_FVG"
                seen["none"] += 1
            elif ok:
                assert z0 is not None and z1 == z0 and k1 not in ("NO_FVG", FVG_BODY_LT_MIN)
                seen["kept"] += 1
            else:
                assert z0 is not None and z1 is None and k1 == FVG_BODY_LT_MIN
                seen["vetoed"] += 1
        assert fb.get(FVG_BODY_LT_MIN, 0) == sum(1 for d in lb if d[4] == FVG_BODY_LT_MIN)
    assert seen["none"] > 0 and seen["kept"] > 0 and seen["vetoed"] > 0, seen


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                                       # per recipe and fixture


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(decided, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the arming bars ``decided``, the rest an even grid from 10 %."""
    picks = {decided[j] for j in np.linspace(0, len(decided) - 1, min(CUTS // 2, len(decided))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


@pytest.mark.parametrize("name, v", [("e1-i4-c2-fvg-ob-1", 0.6), ("e1-i4-c2-fvg-ob-2", 0.8)])
def test_zone_decision_does_not_depend_on_later_bars(monkeypatch, name, v):
    """Cut right after the close of arming bars (and a grid): every arming decision up to the cut is unchanged."""
    rec = parse_recipe(_with(BASES[name], v))
    cfg = RunConfig(entry_tf=TF)
    on_cut = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, TF, symbol)
        t = data[TF].index.to_numpy(dtype=np.int64)
        _, full = _spy_run(monkeypatch, rec, cfg, data, symbol, v)
        decided = sorted({d[0] for d in full if d[4] == FVG_BODY_LT_MIN or d[3] is not None})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20 and decided, symbol
        for k in cuts:
            _, part = _spy_run(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + TF_MS[TF]), symbol, v)
            want = [d for d in full if d[0] <= k]
            assert part == want, (symbol, k)
            on_cut.update("zone" if d[3] is not None else d[4] for d in want if d[0] == k)
    assert on_cut[FVG_BODY_LT_MIN] > 0 and on_cut["zone"] > 0, on_cut      # decided on the cut bar itself
