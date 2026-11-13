"""Part ``entry.retest`` (H-e3-i6-3m-1, c1-patterns; the same part and key as H-e3-i6-5m-2): a resting limit fills only
after a closed rejection bar.

Schema: ``entry.retest`` — a boolean; absent, null or false = off and left out of ``recipe_hash`` (every existing hash
is unchanged), only true enters it; any non-bool value is rejected. Valid with every ``entry.zone`` (every Zone has a
top and a bot).

Rule: at arming (``core._Run.arm``) the cand (``u2algo.parts.entry.RetestCand``) keeps the zone's top / bot next to the
limit z.px, with ``touched`` / ``confirmed`` false. Near edge = top for a long, bot for a short; far edge = bot for a
long, top for a short. In ``core._Run.advance_cands``, on each closed entry bar i > created:
(a) a confirmed cand takes today's branch unchanged (fill / OFF_SESSION, then EXPIRED, MISSED, BIAS_FLIP);
(b) an unconfirmed cand replaces the fill step (``u2algo.parts.entry.retest_step``): bar i reaching the near edge
    (``reached``, the fill test and fill_rule) sets touched; a close beyond the far edge (long close < bot, short
    close > top) cancels it, funnel ``ZONE_BROKEN`` (terminal); else a bar that reached the near edge and closed strictly
    beyond it in the trade direction (long close > top, short close < bot) sets confirmed — no fill and no event on
    bar i, the earliest fill is bar i + 1 at the unchanged limit within the same expiry. If still active, today's
    expiry / MISSED / BIAS_FLIP checks run on bar i; a touched, still unconfirmed cand ends under ``NO_REJECTION``
    instead (an untouched or confirmed one keeps the base key). ``filters.session_utc`` gates fills only.
Off, the engine path, trades and funnel are identical to today. ARMED = FILLED + OFF_SESSION + EXPIRED + MISSED +
BIAS_FLIP + ZONE_BROKEN + NO_REJECTION + the cands still resting after the last bar.

The fixtures have no 3m frame: the engine tests run the request recipes at 5m (and the ported recipes at their legacy
entry TF); the stub replays use 3m bars."""
import copy
import dataclasses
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
from u2algo.engine.positions import HOUR_MS
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.parts import entry as entry_part
from u2algo.parts.entry import NO_REJECTION, ZONE_BROKEN, RetestCand, Zone, price_in, retest_end_key, retest_step
from u2algo.parts.filters import OFF_SESSION
from u2algo.parts.trigger import Setup
from u2algo.recipe import ZONES, Entry, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}           # `python -m u2algo validate recipes/*.yaml` before this part existed
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
# the request's two challengers = their bases + entry.retest true
REQUESTS = {"e3-i6-c1-patterns-1": "gen/e1-i6-s3-regime-2", "e3-i6-c1-patterns-2": "gen/e3-i5-comparator-3"}
BASE_HASHES = {"gen/e1-i6-s3-regime-2": "de3f5dd33897", "gen/e3-i5-comparator-3": "9a6b97884dc4"}
# one recipe per entry.zone (every zone is valid with the key)
ZONE_RECIPES = {"break_window_ob_bb": "wick_4h", "choch_ob": "sweep_1h", "pre_choch_fvg": "pin_fvg_touch",
                "box_edge": "gen/e3-i1-s3-regime-1", "level_reclaim": "gen/e3-i1-c1-patterns-1"}
BASE1 = "gen/e1-i6-s3-regime-2"                     # the 3m champion (base of the first challenger)
ABSENT = object()                                   # _with: leave the key out of the entry block
RULES = ["touch", "through"]
END_KEYS = ("FILLED", OFF_SESSION, "EXPIRED", "MISSED", "BIAS_FLIP", ZONE_BROKEN, NO_REJECTION)
D0 = 1756684800000                                  # 2025-09-01 00:00 UTC
M3, MIN = TF_MS["3m"], 60_000


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    if value is ABSENT:
        raw["entry"].pop("retest", None)
    else:
        raw["entry"]["retest"] = value
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_retest_loads_from_the_entry_block():
    assert parse_recipe(_with(_path("pin_fvg_touch"), True)).entry.retest is True
    assert parse_recipe(_with(_path("pin_fvg_touch"), False)).entry.retest is False
    e = parse_recipe(_with(_path(BASE1), True)).entry
    assert (e.zone, e.price, e.fvg_body_min, e.leg_discount, e.retest) == ("pre_choch_fvg", "touch", 0.6, None, True)


def test_retest_is_keyword_only_and_defaults_to_off():
    """The earlier fields keep their positions (``fvg_body_min`` stays the last field and the third positional one)."""
    assert Entry(zone="pre_choch_fvg", price="touch").retest is None
    e = Entry("pre_choch_fvg", "touch", 0.6, retest=True)
    assert (e.fvg_body_min, e.retest, e.leg_discount) == (0.6, True, None)
    with pytest.raises(TypeError):
        Entry("pre_choch_fvg", "touch", 0.6, True)
    assert [f.name for f in dataclasses.fields(Entry)] == ["zone", "price", "leg_discount", "retest", "fvg_body_min"]


@pytest.mark.parametrize("name", [*PORTED, BASE1])
def test_absent_and_null_key_load_as_none(name):
    raw = _raw(_path(name))
    assert "retest" not in raw["entry"]
    assert parse_recipe(raw).entry.retest is None
    assert parse_recipe(_with(_path(name), None)).entry.retest is None


@pytest.mark.parametrize("bad", [1, 0, "yes", "true", 1.0, [True], {"on": True}])
def test_non_bool_retest_rejected(bad):
    with pytest.raises(ValueError) as e:
        parse_recipe(_with(_path("pin_fvg_touch"), bad))
    assert f"entry.retest: expected true/false, got {bad!r}" in str(e.value)


def test_invalid_retest_is_listed_with_the_other_errors():
    raw = _with(_path("pin_fvg_touch"), "yes")
    raw["lifecycle"]["max_pending"] = True
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "entry.retest: expected true/false" in str(e.value) and "lifecycle.max_pending" in str(e.value)


def test_the_other_entry_keys_stay_required_and_unknown_keys_rejected():
    raw = _with(_path("pin_fvg_touch"), True)
    del raw["entry"]["price"]
    with pytest.raises(ValueError, match=r"entry\.price: missing key"):
        parse_recipe(raw)
    raw = _with(_path("pin_fvg_touch"), True)
    raw["entry"]["retests"] = True
    with pytest.raises(ValueError, match=r"entry\.retests: unknown key"):
        parse_recipe(raw)


@pytest.mark.parametrize("name", sorted(PORTED))
def test_unset_retest_keeps_the_pinned_hash(name):
    absent, null, false = (parse_recipe(_with(_path(name), v)) for v in (ABSENT, None, False))
    assert recipe_hash(load_recipe(_path(name))) == PORTED[name]
    assert recipe_hash(absent) == recipe_hash(null) == recipe_hash(false) == PORTED[name]
    assert diff_recipes(absent, null) == [] and absent.entry == null.entry


@pytest.mark.parametrize("name", sorted(BASE_HASHES))
def test_unset_retest_keeps_the_request_base_hashes(name):
    assert recipe_hash(load_recipe(_path(name))) == BASE_HASHES[name]
    assert {recipe_hash(parse_recipe(_with(_path(name), v))) for v in (ABSENT, None, False)} == {BASE_HASHES[name]}


@pytest.mark.parametrize("path", sorted((ROOT / "recipes").glob("*.yaml")) + sorted(GEN.glob("*.yaml")),
                         ids=lambda p: p.stem)
def test_every_recipe_on_disk_hashes_as_without_the_key(path):
    """Also the uncommitted ones of this iteration; a file that does not load yet (it waits for another part) or that
    sets the key (it changes the logic) is skipped."""
    raw = _raw(path)
    if (raw.get("entry") or {}).get("retest") is True:
        pytest.skip(f"{path.name} sets entry.retest")
    try:
        r = load_recipe(path)
    except ValueError as e:
        pytest.skip(f"{path.name} does not load here: {e}")
    assert {recipe_hash(parse_recipe(_with(path, v))) for v in (ABSENT, None, False)} == {recipe_hash(r)}


@pytest.mark.parametrize("name", [*PORTED, *BASE_HASHES])
def test_set_retest_is_logic_for_the_hash_and_the_diff(name):
    base, on = load_recipe(_path(name)), parse_recipe(_with(_path(name), True))
    assert recipe_hash(on) != recipe_hash(base)
    assert diff_recipes(base, on) == [("entry.retest", None, True)]
    assert diff_recipes(on, base) == [("entry.retest", True, None)]
    assert recipe_hash(parse_recipe(_with(_path(name), True))) == recipe_hash(on)


@pytest.mark.parametrize("zone", ZONES)
def test_retest_is_valid_with_every_zone(zone):
    assert set(ZONE_RECIPES) == set(ZONES)
    base = load_recipe(_path(ZONE_RECIPES[zone]))
    on = parse_recipe(_with(_path(ZONE_RECIPES[zone]), True))
    assert base.entry.zone == on.entry.zone == zone and on.entry.retest is True
    assert recipe_hash(on) != recipe_hash(base)


def test_retest_works_with_the_other_entry_keys():
    raw = _with(_path("pin_fvg_touch"), True)
    raw["entry"].update(fvg_body_min=0.6, leg_discount={"lo": 0.0, "hi": 0.382}, price="ce")
    e = parse_recipe(raw).entry
    assert (e.retest, e.fvg_body_min, e.leg_discount.hi, e.price) == (True, 0.6, 0.382, "ce")


def test_retest_needs_no_extra_interval():
    for name, tf in LEGACY_TF.items():
        base, on = load_recipe(_path(name)), parse_recipe(_with(_path(name), True))
        assert required_intervals(on, tf) == required_intervals(base, tf)


@pytest.mark.parametrize("name", sorted(REQUESTS))
def test_request_recipes_validate_and_differ_from_their_base_only_by_retest(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    base_path = _path(REQUESTS[name])
    base, rec = load_recipe(base_path), load_recipe(path)
    assert recipe_hash(base) == BASE_HASHES[REQUESTS[name]] and rec.entry.retest is True
    assert diff_recipes(base, rec) == [("entry.retest", None, True), ("name", base.name, name)]
    capsys.readouterr()
    assert main(["diff", str(base_path), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["entry.retest: null -> true", f'name: "{base.name}" -> "{name}"']


# ---- the part: retest_step / retest_end_key ------------------------------------------------------------------------

def _rc(d=1, top=100.0, bot=98.0, **kw):
    return RetestCand(d, 7, top if d == 1 else bot, 97.0 if d == 1 else 103.0, 106.0 if d == 1 else 94.0, math.nan, 0,
                      "pre_choch_fvg", top=top, bot=bot, **kw)


# (dir, (high, low, close), rule) -> (touched, broken, confirmed); long zone 100 / 98, short zone 102 / 100
STEP = [
    (1, (101.5, 99.5, 101.0), "through", (True, False, True)),     # touch, close above top: the rejection
    (1, (100.5, 99.0, 99.5), "through", (True, False, False)),     # touch, close inside the zone
    (1, (100.5, 97.5, 97.8), "through", (True, True, False)),      # close below bot: broken
    (1, (100.5, 99.0, 100.0), "through", (True, False, False)),    # close equal to top: no rejection
    (1, (100.0, 98.0, 98.0), "through", (True, False, False)),     # close equal to bot: not broken
    (1, (101.0, 100.2, 100.6), "through", (False, False, False)),  # never reaches top
    (1, (106.5, 100.2, 105.0), "through", (False, False, False)),  # closes above top without a touch: no rejection
    (1, (101.0, 100.0, 100.5), "touch", (True, False, True)),      # low = top: a touch under ``touch`` ...
    (1, (101.0, 100.0, 100.5), "through", (False, False, False)),  # ... not under ``through``
    (1, (101.0, 99.0, math.nan), "through", (True, False, False)),  # a NaN close neither breaks nor confirms
    (-1, (100.5, 99.0, 99.5), "through", (True, False, True)),     # short: touch bot, close below it
    (-1, (100.2, 99.4, 99.6), "through", (True, False, True)),
    (-1, (102.6, 99.5, 102.3), "through", (True, True, False)),    # close above top: broken
    (-1, (101.0, 99.0, 100.0), "through", (True, False, False)),   # close equal to bot: no rejection
    (-1, (102.5, 100.5, 102.0), "through", (True, False, False)),  # close equal to top: not broken
    (-1, (99.8, 98.0, 99.0), "through", (False, False, False)),    # below bot without a touch: no rejection
    (-1, (100.0, 99.0, 99.5), "touch", (True, False, True)),       # high = bot: a touch under ``touch`` only
    (-1, (100.0, 99.0, 99.5), "through", (False, False, False)),
]


@pytest.mark.parametrize("d, bar, rule, want", STEP)
def test_retest_step(d, bar, rule, want):
    cd = _rc(d) if d == 1 else _rc(-1, 102.0, 100.0)
    broken = retest_step(cd, *bar, rule)
    assert (cd.touched, broken, cd.confirmed) == want
    assert (cd.limit, cd.active, cd.waited) == (100.0, True, 0)                          # nothing else changes


def test_touched_is_sticky():
    cd = _rc(touched=True)
    assert retest_step(cd, 101.0, 100.2, 100.6, "through") is False
    assert cd.touched and not cd.confirmed


def test_unknown_fill_rule_is_an_error():
    with pytest.raises(ValueError, match="fill_rule"):
        retest_step(_rc(), 101.5, 99.5, 101.0, "wick")


@pytest.mark.parametrize("key", ["EXPIRED", "MISSED", "BIAS_FLIP"])
def test_retest_end_key(key):
    assert retest_end_key(Cand(1, 7, 100.0, 97.0, 106.0, math.nan, 0, "x"), key) == key       # off: a plain cand
    assert retest_end_key(_rc(), key) == key                                                # untouched
    assert retest_end_key(_rc(touched=True), key) == NO_REJECTION                           # touched, unconfirmed
    assert retest_end_key(_rc(touched=True, confirmed=True), key) == key                    # confirmed


def test_retest_cand_is_a_cand_with_the_zone_edges():
    cd = _rc()
    assert isinstance(cd, Cand) and (cd.top, cd.bot, cd.touched, cd.confirmed) == (100.0, 98.0, False, False)
    assert (cd.waited, cd.active) == (0, True)
    with pytest.raises(TypeError):
        RetestCand(1, 7, 100.0, 97.0, 106.0, math.nan, 0, "x")                             # top / bot required


# ---- the engine hook: core._Run.arm + advance_cands on a stub run (real arm, real run loop) ----------------------

LONG = {"zone": (100.0, 98.0), "stop": 97.0, "tp1": 106.0, "arm": (103.0, 101.0, 102.0)}
SHORT = {"zone": (102.0, 100.0), "stop": 103.0, "tp1": 94.0, "arm": (99.0, 97.0, 98.0)}
SL_BAR = {1: (100.5, 96.5, 97.0), -1: (103.5, 100.0, 103.2)}          # the position's stop (97 / 103)
QUIET = {1: (101.0, 100.2, 100.6), -1: (99.8, 98.5, 99.0)}            # never reaches the near edge, stop or TP1
REJECT = {1: (101.5, 99.5, 101.0), -1: (100.5, 99.0, 99.5)}           # touch + close beyond the near edge
INSIDE = {1: (100.5, 99.0, 99.5), -1: (101.0, 100.5, 100.8)}          # touch + close inside the zone


class _Targets:
    """TP stub: the fixed TP1 of the scenario, no TP2."""

    def __init__(self, tp1):
        self.tp1 = tp1

    def pick(self, i, d, px, risk, cl, rng=None):
        return self.tp1, math.nan, ""


def _recipe(retest=True, price="touch", session=None):
    """The 3m champion with ``entry.retest`` / ``entry.price``; stop = the setup extreme (anchor ext, 0 %)."""
    raw = _with(_path(BASE1), retest)
    raw["entry"]["price"] = price
    raw["sl"] = {"anchor": "ext", "buffer_pct": 0.0, "buffer_atr": None}
    raw["filters"] = {"min_risk_pct": 0.5, "session_utc": session}
    return parse_recipe(raw)


def _replay(monkeypatch, bars, d=1, retest=True, price="touch", rule="through", session=None, bias=None, t0=D0,
            expiry=10, zones=None):
    """Arm one setup per ``zones`` key (default: the scenario zone) of direction ``d`` on entry bar 0 (3m, opening at
    ``t0``, whose close lies beyond the limit) through the real ``_Run.arm``, then replay ``bars`` [(high, low,
    close)] as bars 1.. through the real ``_Run.run``; expiry ``expiry`` bars."""
    sc = LONG if d == 1 else SHORT
    zones = zones or {7: sc["zone"]}

    def zone(cfg, ch, i, s, brk):
        top, bot = zones[s.key]
        return Zone(top, bot, price_in(price, s.dir, top, bot))

    monkeypatch.setattr(entry_part, "find_zone", zone)
    rec = _recipe(retest, price, session)
    rows = [sc["arm"], *bars]
    n = len(rows)
    run = core._Run.__new__(core._Run)
    run.r, run.rule = rec, rule
    h, l, c = (np.array([b[k] for b in rows], dtype=float) for k in range(3))
    run.ch = SimpleNamespace(t=t0 + np.arange(n, dtype=np.int64) * M3, h=h, l=l, c=c, atr14=np.ones(n))
    run.bias = None if bias is None else np.asarray(bias)
    run.session, run.kronos, run.targets = rec.filters.session_utc, None, _Targets(sc["tp1"])
    run.entry_ms, run.expiry, run.window = M3, expiry, 0.0
    run.funnel, run.cands, run.pending, run.events = Counter(), [], [], []
    run.setups = [Setup(dir=d, key=k, ext=sc["stop"], anchor_t=0, reg_i=0, act_i=0, win_i=0) for k in zones]
    run.register = lambda i, s: run.arm(i, s, None)
    return run, run.run("TESTUSDT")


def _counts(res):
    return {k: v for k, v in res.funnel.items() if v}


def _kinds(res):
    return [e["kind"] for e in res.events]


def _t(run, i):
    return int(run.ch.t[i])


@pytest.mark.parametrize("d", [1, -1])
def test_arming_keeps_the_zone_edges_and_off_keeps_the_plain_cand(monkeypatch, d):
    run, res = _replay(monkeypatch, [], d=d)
    [cd] = run.cands
    top, bot = (LONG if d == 1 else SHORT)["zone"]
    assert type(cd) is RetestCand and (cd.top, cd.bot, cd.touched, cd.confirmed) == (top, bot, False, False)
    assert (cd.dir, cd.limit, cd.sl, cd.tp1, cd.created, cd.src) == (d, 100.0, (LONG if d == 1 else SHORT)["stop"],
                                                                     (LONG if d == 1 else SHORT)["tp1"], 0,
                                                                     "pre_choch_fvg")
    for retest in (ABSENT, None, False):
        off, off_res = _replay(monkeypatch, [], d=d, retest=retest)
        [plain] = off.cands
        assert type(plain) is Cand and dataclasses.astuple(plain) == dataclasses.astuple(cd)[:10]
        assert off_res.events == res.events and _counts(off_res) == _counts(res) == {"ARMED": 1}


def test_long_rejection_then_fill_on_a_later_bar(monkeypatch):
    bars = [(101.5, 99.5, 101.0), (102.0, 100.5, 101.5), (101.0, 99.8, 100.5), SL_BAR[1]]
    run, res = _replay(monkeypatch, bars[:1])
    assert _counts(res) == {"ARMED": 1} and run.cands[0].confirmed and run.cands[0].touched     # bar 1: confirmed
    run, res = _replay(monkeypatch, bars[:2])
    assert _counts(res) == {"ARMED": 1} and len(run.cands) == 1                                # bar 2: rests on
    run, res = _replay(monkeypatch, bars)
    assert _counts(res) == {"ARMED": 1, "FILLED": 1} and run.cands == []
    [t] = res.trades
    assert (t.open_t, t.entry, t.dir, t.why) == (_t(run, 3), 100.0, 1, "SL")
    assert _kinds(res) == ["ARMED", "FILLED", "CLOSED"] and res.events[1]["t"] == _t(run, 3)
    off_run, off = _replay(monkeypatch, bars, retest=False)                                    # off: fills on bar 1
    assert _counts(off) == {"ARMED": 1, "FILLED": 1} and off.trades[0].open_t == _t(off_run, 1)


def test_long_touch_inside_then_rejection_then_fill(monkeypatch):
    bars = [(100.5, 99.0, 99.5), (100.8, 99.6, 100.6), (100.5, 99.9, 100.2), SL_BAR[1]]
    run, res = _replay(monkeypatch, bars[:1])
    assert run.cands[0].touched and not run.cands[0].confirmed
    run, res = _replay(monkeypatch, bars[:2])
    assert run.cands[0].confirmed and _counts(res) == {"ARMED": 1}
    run, res = _replay(monkeypatch, bars)
    assert _counts(res) == {"ARMED": 1, "FILLED": 1} and res.trades[0].open_t == _t(run, 3)


def test_long_close_below_bot_breaks_the_zone(monkeypatch):
    run, res = _replay(monkeypatch, [(100.5, 97.5, 97.8), REJECT[1], (101.0, 99.5, 100.5)])
    assert _counts(res) == {"ARMED": 1, ZONE_BROKEN: 1} and run.cands == []
    assert res.trades == [] and _kinds(res) == ["ARMED", "CANCELLED"]          # terminal: the later bars fill nothing
    assert res.events[1]["reason"] == ZONE_BROKEN                              # plan D: a resting limit is pulled


def test_long_close_at_top_is_no_rejection_and_ends_as_no_rejection(monkeypatch):
    bars = [(100.5, 99.0, 100.0)] + [(99.9, 99.0, 99.5)] * 10                  # bars 1 .. 11
    run, res = _replay(monkeypatch, bars[:-1])                                 # through bar 10: waited 10, rests on
    assert _counts(res) == {"ARMED": 1} and run.cands[0].touched and not run.cands[0].confirmed
    run, res = _replay(monkeypatch, bars)                                      # bar 11: waited 11 > 10
    assert _counts(res) == {"ARMED": 1, NO_REJECTION: 1} and res.funnel.get("EXPIRED", 0) == 0 and run.cands == []
    assert _kinds(res) == ["ARMED", "CANCELLED"] and res.events[1]["reason"] == NO_REJECTION


def test_long_untouched_cand_expires_under_the_base_key(monkeypatch):
    run, res = _replay(monkeypatch, [QUIET[1]] * 11)
    assert _counts(res) == {"ARMED": 1, "EXPIRED": 1} and res.funnel.get(NO_REJECTION, 0) == 0
    off_run, off = _replay(monkeypatch, [QUIET[1]] * 11, retest=False)
    assert _counts(off) == _counts(res) and off.events == res.events


def test_confirmed_cand_reaching_tp1_first_is_missed(monkeypatch):
    run, res = _replay(monkeypatch, [REJECT[1], (106.5, 100.5, 105.0)])
    assert _counts(res) == {"ARMED": 1, "MISSED": 1} and res.trades == []


def test_touched_unconfirmed_cand_reaching_tp1_is_no_rejection(monkeypatch):
    run, res = _replay(monkeypatch, [INSIDE[1], (106.5, 100.2, 105.0)])
    assert _counts(res) == {"ARMED": 1, NO_REJECTION: 1} and res.funnel.get("MISSED", 0) == 0


def test_untouched_cand_reaching_tp1_is_missed(monkeypatch):
    run, res = _replay(monkeypatch, [(106.5, 100.5, 105.0)])
    assert _counts(res) == {"ARMED": 1, "MISSED": 1}


def test_short_mirror(monkeypatch):
    bars = [(100.5, 99.0, 99.5), (100.2, 99.4, 99.6), SL_BAR[-1]]
    run, res = _replay(monkeypatch, bars[:1], d=-1)
    assert run.cands[0].confirmed and _counts(res) == {"ARMED": 1}
    run, res = _replay(monkeypatch, bars, d=-1)
    assert _counts(res) == {"ARMED": 1, "FILLED": 1}
    [t] = res.trades
    assert (t.dir, t.entry, t.open_t, t.why) == (-1, 100.0, _t(run, 2), "SL")
    off_run, off = _replay(monkeypatch, bars, d=-1, retest=False)                 # off: fills on bar 1
    assert off.trades[0].open_t == _t(off_run, 1)
    run, res = _replay(monkeypatch, [(102.6, 99.5, 102.3), REJECT[-1], (100.2, 99.4, 99.6)], d=-1)
    assert _counts(res) == {"ARMED": 1, ZONE_BROKEN: 1} and res.trades == []


@pytest.mark.parametrize("d", [1, -1])
def test_short_and_long_no_rejection_and_missed(monkeypatch, d):
    tp_bar = {1: (106.5, 100.2, 105.0), -1: (99.8, 93.5, 95.0)}[d]           # TP1 106 / 94, near edge not reached
    _, res = _replay(monkeypatch, [INSIDE[d], tp_bar], d=d)
    assert _counts(res) == {"ARMED": 1, NO_REJECTION: 1}
    _, res = _replay(monkeypatch, [REJECT[d], tp_bar], d=d)
    assert _counts(res) == {"ARMED": 1, "MISSED": 1}


def test_session_gates_the_fill_not_the_rejection_bar(monkeypatch):
    """session {0, 17}: the rejection bar opens 18:00 UTC and still confirms; the next bar reaching the limit opens
    18:03 UTC -> OFF_SESSION, no FILLED."""
    t0 = D0 + 17 * HOUR_MS + 57 * MIN                                           # arming bar 17:57 UTC
    win = {"start_h": 0, "end_h": 17}
    run, res = _replay(monkeypatch, [REJECT[1]], session=win, t0=t0)
    assert _t(run, 1) == D0 + 18 * HOUR_MS and run.cands[0].confirmed and _counts(res) == {"ARMED": 1}
    run, res = _replay(monkeypatch, [REJECT[1], (101.0, 99.8, 100.5)], session=win, t0=t0)
    assert _t(run, 2) == D0 + 18 * HOUR_MS + 3 * MIN
    assert _counts(res) == {"ARMED": 1, OFF_SESSION: 1} and res.funnel.get("FILLED", 0) == 0 and res.trades == []
    _, res = _replay(monkeypatch, [REJECT[1], (101.0, 99.8, 100.5)], t0=t0)  # control: no session -> fills on bar 2
    assert _counts(res) == {"ARMED": 1, "FILLED": 1}


def test_session_in_window_fill_after_an_off_session_rejection(monkeypatch):
    t0 = D0 + 23 * HOUR_MS + 54 * MIN                                           # arming bar 23:54 UTC
    run, res = _replay(monkeypatch, [REJECT[1], (101.0, 99.8, 100.5), SL_BAR[1]], session={"start_h": 0, "end_h": 17},
                       t0=t0)                                                    # rejection 23:57, fill 00:00
    assert _counts(res) == {"ARMED": 1, "FILLED": 1} and res.trades[0].open_t == D0 + 24 * HOUR_MS


@pytest.mark.parametrize("rule", RULES)
def test_no_fill_on_the_confirming_bar(monkeypatch, rule):
    bars = [(101.0, 99.2, 100.4), (100.5, 99.9, 100.2), SL_BAR[1]]             # bar 1 confirms and trades through 100
    run, res = _replay(monkeypatch, bars[:1], rule=rule)
    assert _counts(res) == {"ARMED": 1} and run.cands[0].confirmed and res.events[1:] == []
    run, res = _replay(monkeypatch, bars, rule=rule)
    assert _counts(res) == {"ARMED": 1, "FILLED": 1} and res.trades[0].open_t == _t(run, 2)


def test_price_ce_fills_at_the_midpoint_only_after_the_rejection(monkeypatch):
    bars = [(101.0, 98.5, 100.5), (100.0, 98.9, 99.5), SL_BAR[1]]               # limit 99 = (100 + 98) / 2
    run, res = _replay(monkeypatch, bars[:1], price="ce")
    assert run.cands[0].limit == 99.0 and run.cands[0].confirmed and _counts(res) == {"ARMED": 1}
    run, res = _replay(monkeypatch, bars, price="ce")
    assert _counts(res) == {"ARMED": 1, "FILLED": 1}
    [t] = res.trades
    assert (t.entry, t.open_t) == (99.0, _t(run, 2))
    off_run, off = _replay(monkeypatch, bars, price="ce", retest=False)        # off: bar 1 trades through 99
    assert off.trades[0].open_t == _t(off_run, 1)


def test_fill_rule_decides_the_touch_of_the_near_edge(monkeypatch):
    bars = [(101.0, 100.0, 100.5), (100.5, 99.5, 100.2), (100.5, 99.5, 100.2), SL_BAR[1]]
    run, res = _replay(monkeypatch, bars, rule="touch")                        # low = 100 touches: confirmed on bar 1
    assert res.trades[0].open_t == _t(run, 2)
    run, res = _replay(monkeypatch, bars, rule="through")                      # no touch on bar 1, confirmed on bar 2
    assert res.trades[0].open_t == _t(run, 3)


def test_confirmed_cand_takes_the_base_branch_even_below_bot(monkeypatch):
    run, res = _replay(monkeypatch, [REJECT[1], (100.0, 97.5, 97.8), SL_BAR[1]])
    assert _counts(res) == {"ARMED": 1, "FILLED": 1} and res.funnel.get(ZONE_BROKEN, 0) == 0
    assert res.trades[0].open_t == _t(run, 2)


def test_zone_broken_comes_before_the_expiry(monkeypatch):
    _, res = _replay(monkeypatch, [QUIET[1]] * 10 + [(100.5, 97.5, 97.8)])     # bar 11: waited 11 > 10, closes < 98
    assert _counts(res) == {"ARMED": 1, ZONE_BROKEN: 1}


def test_confirmed_on_the_expiry_bar_expires_under_the_base_key(monkeypatch):
    _, res = _replay(monkeypatch, [QUIET[1]] * 10 + [REJECT[1]])
    assert _counts(res) == {"ARMED": 1, "EXPIRED": 1}
    _, res = _replay(monkeypatch, [INSIDE[1]] * 10 + [QUIET[1]])               # touched, never confirmed
    assert _counts(res) == {"ARMED": 1, NO_REJECTION: 1}


def test_confirmation_keeps_the_expiry_counted_from_arming(monkeypatch):
    bars = [QUIET[1]] * 9 + [REJECT[1], (101.0, 99.8, 100.5), SL_BAR[1]]      # confirmed on bar 10, fill bar 11
    run, res = _replay(monkeypatch, bars)
    assert _counts(res) == {"ARMED": 1, "FILLED": 1} and res.trades[0].open_t == _t(run, 11)
    bars = [QUIET[1]] * 9 + [REJECT[1], QUIET[1], (101.0, 99.8, 100.5)]       # bar 11 quiet: expired, bar 12 nothing
    _, res = _replay(monkeypatch, bars)
    assert _counts(res) == {"ARMED": 1, "EXPIRED": 1}


@pytest.mark.parametrize("bars, key", [([QUIET[1]], "BIAS_FLIP"), ([INSIDE[1]], NO_REJECTION),
                                       ([REJECT[1]], "BIAS_FLIP")])
def test_bias_flip(monkeypatch, bars, key):
    _, res = _replay(monkeypatch, bars, bias=[1, -1])
    assert _counts(res) == {"ARMED": 1, key: 1}


def test_bias_flip_after_a_touch_on_an_earlier_bar_is_no_rejection(monkeypatch):
    _, res = _replay(monkeypatch, [INSIDE[1], QUIET[1]], bias=[1, 1, -1])
    assert _counts(res) == {"ARMED": 1, NO_REJECTION: 1}


def test_two_cands_are_decided_independently(monkeypatch):
    """A (zone 100 / 98, limit 100) and B (zone 99 / 97, limit 99): bar 1 rejects B only (close 99.5), bar 2 fills B;
    A, touched and never confirmed, ends NO_REJECTION at the expiry."""
    bars = [(101.0, 98.5, 99.5), (100.5, 98.8, 99.2)] + [(99.9, 99.0, 99.5)] * 9
    run, res = _replay(monkeypatch, bars, zones={1: (100.0, 98.0), 2: (99.0, 97.0)})
    assert _counts(res) == {"ARMED": 2, "FILLED": 1, NO_REJECTION: 1}
    assert _kinds(res) == ["ARMED", "ARMED", "FILLED", "CANCELLED"] and res.events[2]["entry"] == 99.0
    assert res.events[3]["reason"] == NO_REJECTION and res.events[3]["limit"] == 100.0
    assert res.events[2]["t"] == _t(run, 2)


def test_a_confirmed_fill_while_a_position_is_open_is_skipped(monkeypatch):
    bars = [REJECT[1], (100.5, 98.8, 99.5), (100.5, 98.8, 99.5)]
    _, res = _replay(monkeypatch, bars, zones={1: (100.0, 98.0), 2: (99.0, 97.0)})
    # bar 1: both touched, A confirmed (close 101 > 100), B confirmed (101 > 99); bar 2: both fill, B is SKIPPED
    assert _counts(res) == {"ARMED": 2, "FILLED": 2, "SKIPPED": 1}


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(_path(BASE1), True))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, "5m", "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf="5m"), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


# the request bases at 5m (e3-i5-comparator-3 arms nothing on the slices: identity only) and sweep_1h at 5m (most arms)
ENGINE = [*LEGACY_TF.items(), (BASE1, "5m"), ("gen/e3-i5-comparator-3", "5m"), ("sweep_1h", "5m")]


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name, tf", ENGINE)
def test_unset_retest_runs_as_the_recipe_without_the_key(name, tf, symbol):
    base = load_recipe(_path(name))
    cfg = RunConfig(entry_tf=tf)
    data = _data(base, tf, symbol)
    a = run_symbol(base, cfg, data, symbol)
    for value in (None, False):
        b = run_symbol(parse_recipe(_with(_path(name), value)), cfg, data, symbol)
        assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
        assert a.events == b.events and ZONE_BROKEN not in b.funnel and NO_REJECTION not in b.funnel


def _replay_full(rec, tf, symbol):
    run = core._Run(rec, RunConfig(entry_tf=tf), _data(rec, tf, symbol), symbol)
    return run, run.run(symbol)


def test_funnel_partition_on_a_full_replay():
    """ARMED == FILLED + OFF_SESSION + EXPIRED + MISSED + BIAS_FLIP + ZONE_BROKEN + NO_REJECTION + the cands still
    resting after the last bar, with the part on and off."""
    seen = Counter()
    for name, tf in ENGINE:
        for symbol in SYMBOLS:
            for value in (True, None):
                rec = parse_recipe(_with(_path(name), value))
                run, res = _replay_full(rec, tf, symbol)
                f = res.funnel
                assert f.get("ARMED", 0) == sum(f.get(k, 0) for k in END_KEYS) + len(run.cands), (name, tf, symbol)
                assert all(isinstance(cd, RetestCand) == bool(value) for cd in run.cands)
                if value:
                    seen.update({k: f.get(k, 0) for k in END_KEYS})
    # the slices end no touched, unconfirmed cand (NO_REJECTION 0 on every run here); the stub replays above cover it
    assert seen[ZONE_BROKEN] > 0 and seen["FILLED"] > 0 and seen["MISSED"] > 0, seen


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                                       # per (recipe, TF) and fixture
# the first request recipe's base (pre_choch_fvg) at 5m, sweep_1h (choch_ob) and wick_4h (break_window_ob_bb) at 15m
LOOKAHEAD = [(BASE1, "5m", ("CONFIRMED", "FILLED", ZONE_BROKEN)),
             ("sweep_1h", "15m", ("TOUCHED", "CONFIRMED", "FILLED", ZONE_BROKEN, "MISSED")),
             ("wick_4h", "15m", ("CONFIRMED", ZONE_BROKEN, "MISSED"))]


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(decided, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``decided``, the rest an even grid from 10 %."""
    picks = {decided[j] for j in np.linspace(0, len(decided) - 1, min(CUTS // 2, len(decided))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


def _decisions(monkeypatch, rec, cfg, data, symbol):
    """Per entry bar i: (i, cand, what) for each resting retest cand whose state changes on it — TOUCHED, CONFIRMED,
    FILLED or ENDED — and (i, "funnel", delta) when advance_cands changed the funnel."""
    log = []
    with monkeypatch.context() as m:
        advance = core._Run.advance_cands

        def spy(self, i):
            live = [(cd, cd.touched, cd.confirmed) for cd in self.cands if cd.created < i]
            before = Counter(self.funnel)
            fired = advance(self, i)
            for cd, touched, confirmed in live:
                cid = (cd.trig_t, cd.created, cd.dir, float(cd.limit), float(cd.top), float(cd.bot))
                if cd.touched and not touched:
                    log.append((i, cid, "TOUCHED"))
                if cd.confirmed and not confirmed:
                    log.append((i, cid, "CONFIRMED"))
                if any(cd is x for x in fired):
                    assert confirmed, (i, cid)                          # a fill needs a rejection on an earlier bar
                    log.append((i, cid, "FILLED"))
                elif not cd.active:
                    log.append((i, cid, "ENDED"))
            delta = tuple(sorted((k, v - before.get(k, 0)) for k, v in self.funnel.items() if v != before.get(k, 0)))
            if delta:
                log.append((i, "funnel", delta))
            return fired

        m.setattr(core._Run, "advance_cands", spy)
        run_symbol(rec, cfg, data, symbol)
    return log


@pytest.mark.parametrize("name, tf, kinds", LOOKAHEAD)
def test_retest_decisions_do_not_depend_on_later_bars(monkeypatch, name, tf, kinds):
    """Cuts right after the close of decision bars (and a grid): every touch / rejection / fill / ZONE_BROKEN /
    NO_REJECTION decision up to the cut is unchanged."""
    rec = parse_recipe(_with(_path(name), True))
    cfg = RunConfig(entry_tf=tf)
    on_cut = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        full = _decisions(monkeypatch, rec, cfg, data, symbol)
        decided = sorted({d[0] for d in full if d[1] != "funnel" and d[2] in ("CONFIRMED", "ENDED", "FILLED")})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20 and decided, symbol
        for k in cuts:
            part = _decisions(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + TF_MS[tf]), symbol)
            want = [d for d in full if d[0] <= k]
            assert part == want, (symbol, k)
            on_cut.update(d[2] for d in want if d[0] == k and d[1] != "funnel")
            on_cut.update(key for d in want if d[0] == k and d[1] == "funnel" for key, _ in d[2])
    assert all(on_cut[k] > 0 for k in kinds), on_cut                     # decided on the cut bar itself
