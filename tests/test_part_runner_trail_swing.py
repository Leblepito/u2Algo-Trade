"""Part ``lifecycle.runner_trail_swing`` (H-e3-i3-15m-3, e2-trade-mgmt): after TP1 the rest of the position (the
runner) trails the last confirmed entry-TF swing instead of resting at TP2.

Schema: an integer >= 1 (bool and non-integers rejected); absent / null = off and left out of ``recipe_hash``. When it
is set, ``_consistency`` needs tp1_close_pct < 100 (a 100 % TP1 leaves no runner).

Rule (``positions.step`` + ``core._Run.run`` + ``u2algo.parts.trail``): before TP1 nothing changes (stop, fill bar
stop only, same-bar stop first, be_at_r, close_at_utc_h, max_hold_h). On the TP1 fill tp1_close_pct closes at TP1
(maker) and the stop moves to the entry when move_sl_to_be or be_armed, as today, also for a single-target position
(w1 = tp1_close_pct / 100 in step and legs). After TP1: no TP2 exit, no max_hold_h exit; close_at_utc_h as today. With
n = runner_trail_swing, entry bar j is a swing low when low[j] < low[k] for every k in j-n..j-1 and j+1..j+n (strict,
j-n >= 0; swing high mirrored), confirmed at the close of bar j+n. At the close of the TP1 bar and of every later bar i
L = the most recent swing low (long) / high (short) confirmed by bar i's close; sl_now = L only when L is tighter than
sl_now and strictly on the profit side of close[i]; effective from bar i+1's stop check. A stop exit after TP1 is why
``TRAIL``, a taker leg, r = w1 r1 + (1 - w1) (sl_now - entry) dir / risk. No funnel key, no new event kind."""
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
from u2algo.engine.core import RunConfig, SymbolResult, required_intervals, run_symbol
from u2algo.engine.positions import Position, Trade, legs, step
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.parts.portfolio import CONCENTRATED, cap_same_dir, still_open
from u2algo.parts.trail import swing_levels, trail
from u2algo.recipe import Lifecycle, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KEY = "runner_trail_swing"
# `python -m u2algo validate $(git ls-files recipes)` before this part existed
PINNED_HASHES = {
    "gen/e1-i1-c2-fvg-ob-1": "6257b5250826", "gen/e1-i1-c2-fvg-ob-2": "1280269ec1f5",
    "gen/e1-i1-e1-sizing-1": "418cd18c0cb2", "gen/e1-i1-e1-sizing-2": "a002af099332",
    "gen/e1-i1-s2-levels-1": "1e6e43e4edee", "gen/e1-i1-s2-levels-2": "2068b611c311",
    "gen/e1-i10-c2-fvg-ob-1": "bb260270142f", "gen/e1-i10-c2-fvg-ob-2": "4cb9ed141d1d",
    "gen/e1-i10-c3-po3-1": "150fc28b12c2", "gen/e1-i10-s2-levels-1": "17f1ac2caabd",
    "gen/e1-i10-s2-levels-2": "26cf4f86c187", "gen/e1-i2-c1-patterns-1": "e7366c9d4b6f",
    "gen/e1-i2-c1-patterns-2": "9e70df3a2882", "gen/e1-i2-comparator-1": "91285028e8f5",
    "gen/e1-i2-comparator-2": "91285028e8f5", "gen/e1-i2-e1-sizing-1": "b08932acb30f",
    "gen/e1-i2-e1-sizing-2": "39b39faeef6a", "gen/e1-i2-s2-levels-1": "75f9a3661029",
    "gen/e1-i3-comparator-3": "7fcda03c9d18", "gen/e1-i3-e1-sizing-1": "d0d81dde2b26",
    "gen/e1-i3-e1-sizing-2": "779e29e41139", "gen/e1-i3-e2-trade-mgmt-1": "65fe21c4b30d",
    "gen/e1-i3-e2-trade-mgmt-2": "1ed166e16070", "gen/e1-i3-s1-structure-1": "504890bcbd21",
    "gen/e1-i3-s1-structure-2": "eebdca1dff10", "gen/e1-i4-c2-fvg-ob-1": "481751f933ec",
    "gen/e1-i4-c2-fvg-ob-2": "355ca653411f", "gen/e1-i4-e2-trade-mgmt-1": "153e3790e1e5",
    "gen/e1-i4-e2-trade-mgmt-2": "ffa0d290b185", "gen/e1-i5-c1-patterns-1": "b469f0baeb63",
    "gen/e1-i5-c1-patterns-2": "65f345641ff0", "gen/e1-i5-comparator-1": "9d695ebed141",
    "gen/e1-i5-comparator-3": "9d695ebed141", "gen/e1-i5-e2-trade-mgmt-1": "1f04b6c7c7f3",
    "gen/e1-i5-e2-trade-mgmt-2": "5760103b9dab", "gen/e1-i6-c3-po3-1": "9497ec18d747",
    "gen/e1-i6-c3-po3-2": "0a2c53a0f777", "gen/e1-i6-comparator-3": "2d7724ee66d6",
    "gen/e1-i6-e1-sizing-1": "3935bc9bbc89", "gen/e1-i6-e1-sizing-2": "448e3ef43ee0",
    "gen/e1-i6-s3-regime-1": "97cc0c02167c", "gen/e1-i6-s3-regime-2": "de3f5dd33897",
    "gen/e1-i7-comparator-3": "d2d7b48492bf", "gen/e1-i7-e2-trade-mgmt-1": "422126d4fe6c",
    "gen/e1-i7-e2-trade-mgmt-2": "a8a3e5756aa6", "gen/e1-i7-s2-levels-1": "cef189379fff",
    "gen/e1-i7-s2-levels-2": "e8824856568a", "gen/e1-i7-s3-regime-1": "476373d801e0",
    "gen/e1-i7-s3-regime-2": "4b2b7f44675f", "gen/e1-i8-c1-patterns-1": "7e0ab77db1d1",
    "gen/e1-i8-c1-patterns-2": "549371dcb56e", "gen/e1-i8-c2-fvg-ob-1": "78aedd6ab907",
    "gen/e1-i8-comparator-1": "ad607d3c6b61", "gen/e1-i8-comparator-2": "97890a3c8c56",
    "gen/e1-i8-s2-levels-1": "0d7615a26729", "gen/e1-i8-s2-levels-2": "226ecb1daa17",
    "gen/e1-i9-c1-patterns-1": "fb3e2aebe9d5", "gen/e1-i9-c1-patterns-2": "4b7fdccf8fb1",
    "gen/e1-i9-comparator-1": "3b6d3cd24440", "gen/e1-i9-comparator-3": "bda92af9cfab",
    "gen/e1-i9-e1-sizing-1": "fd6dff4e6a62", "gen/e1-i9-e1-sizing-2": "de2ce5c14c5b",
    "gen/e1-i9-e2-trade-mgmt-1": "5c451a812a68", "gen/e1-i9-e2-trade-mgmt-2": "d2a2c4125e58",
    "gen/e2-i1-c3-po3-1": "a9d1e94cd6d9", "gen/e2-i1-c3-po3-2": "d8218be67ba0",
    "gen/e2-i1-e3-guardian-1": "5555bbdb609d", "gen/e2-i1-e3-guardian-2": "20b447761faf",
    "gen/e2-i1-s3-regime-1": "de35968eadf8", "gen/e2-i1-s3-regime-2": "55f4c65d3ced",
    "gen/e2-i10-c1-patterns-1": "6b25f991cf9c", "gen/e2-i10-c1-patterns-2": "55bd71f21a02",
    "gen/e2-i10-comparator-1": "55bd71f21a02", "gen/e2-i10-e2-trade-mgmt-1": "1acd42bf8735",
    "gen/e2-i10-e2-trade-mgmt-2": "3574755ed03b", "gen/e2-i10-s3-regime-1": "4b8c03bad458",
    "gen/e2-i10-s3-regime-2": "0ddbd2fee0b7", "gen/e2-i2-c2-fvg-ob-1": "cd73fa379134",
    "gen/e2-i2-c2-fvg-ob-2": "e9f820bfa5bb", "gen/e2-i2-comparator-3": "fe08d0a273d7",
    "gen/e2-i2-e1-sizing-1": "a8c5f0efe7ab", "gen/e2-i2-e1-sizing-2": "3ef1ab7edea1",
    "gen/e2-i2-s2-levels-1": "da2945cc205a", "gen/e2-i2-s2-levels-2": "a911f84e32ca",
    "gen/e2-i3-c1-patterns-1": "63e9ad40e8de", "gen/e2-i3-c1-patterns-2": "1dc9f171e8e0",
    "gen/e2-i3-comparator-2": "96894ab9f518", "gen/e2-i3-e2-trade-mgmt-1": "6092e2e59f13",
    "gen/e2-i3-e2-trade-mgmt-2": "354d067f846d", "gen/e2-i3-s2-levels-1": "710425fde861",
    "gen/e2-i4-c2-fvg-ob-1": "f41af93b9b6b", "gen/e2-i4-c2-fvg-ob-2": "27936cadf3ae",
    "gen/e2-i4-e1-sizing-1": "f03a18cd2189", "gen/e2-i4-e1-sizing-2": "a3c8b3f131d3",
    "gen/e2-i4-s1-structure-1": "68a0e8640b43", "gen/e2-i5-c1-patterns-1": "a590a6c42429",
    "gen/e2-i5-c1-patterns-2": "797349553058", "gen/e2-i5-s1-structure-1": "b8ccd6a0c309",
    "gen/e2-i5-s1-structure-2": "2ab2e48a3bf7", "gen/e2-i6-c3-po3-1": "77ad265d4e18",
    "gen/e2-i6-c3-po3-2": "25c34d4243dc", "gen/e2-i6-comparator-1": "9acfa4ccdcef",
    "gen/e2-i6-comparator-3": "49b08c2ae04d", "gen/e2-i6-e2-trade-mgmt-1": "a385aae1e1c0",
    "gen/e2-i6-e2-trade-mgmt-2": "6ed634a5f1dc", "gen/e2-i6-s3-regime-1": "c785ae6fd6cb",
    "gen/e2-i6-s3-regime-2": "17edf9006a5e", "gen/e2-i7-c1-patterns-1": "1950d7327ab9",
    "gen/e2-i7-c1-patterns-2": "a40d80210af4", "gen/e2-i7-c2-fvg-ob-1": "f5f74b7b3e05",
    "gen/e2-i7-c2-fvg-ob-2": "2b4d65a4abff", "gen/e2-i7-s2-levels-1": "4e90eeec0e98",
    "gen/e2-i7-s2-levels-2": "77d15af9cf2c", "gen/e2-i8-comparator-3": "7fbaac90c726",
    "gen/e2-i8-e3-guardian-1": "53fa6df65e17", "gen/e2-i8-e3-guardian-2": "11d3c1a03c8b",
    "gen/e2-i8-s2-levels-1": "8bb3b6259e75", "gen/e2-i8-s3-regime-1": "30b209439c62",
    "gen/e2-i9-c2-fvg-ob-1": "10b1ddc7dda9", "gen/e2-i9-c2-fvg-ob-2": "5347de78edc1",
    "gen/e2-i9-comparator-2": "1112da2b61c5", "gen/e2-i9-s1-structure-1": "7ee35324d157",
    "gen/e2-i9-s2-levels-1": "4d59a4b2a1d9", "gen/e2-i9-s2-levels-2": "7a0aa0389d58",
    "gen/e3-i1-c1-patterns-1": "8d5e33721ca5", "gen/e3-i1-c1-patterns-2": "1f00d6c1133c",
    "gen/e3-i1-e3-guardian-1": "077300c1c402", "gen/e3-i1-e3-guardian-2": "f684e314e159",
    "gen/e3-i1-s3-regime-1": "ffc0b61774d8", "gen/e3-i1-s3-regime-2": "11eeb587115b",
    "gen/e3-i2-c2-fvg-ob-1": "f9b83f956d66", "gen/e3-i2-c2-fvg-ob-2": "9159b2298300",
    "gen/e3-i2-e2-trade-mgmt-1": "722aeb701efa", "gen/e3-i2-e2-trade-mgmt-2": "ebc8c51970ae",
    "gen/e3-i2-e3-guardian-1": "b6f96b31d61a", "pin_fvg_ce": "afa1e4be0f4b", "pin_fvg_touch": "4576b9ac17f4",
    "sweep_1h": "3232a3fd1675", "wick_4h": "2f7ff8bf04e4"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
# the request's two challengers = their bases + lifecycle.runner_trail_swing 5
BASES = {"e3-i3-e2-trade-mgmt-1": "gen/e2-i8-e3-guardian-2", "e3-i3-e2-trade-mgmt-2": "gen/e2-i10-comparator-1"}
BASE_HASHES = {"gen/e2-i8-e3-guardian-2": "11d3c1a03c8b", "gen/e2-i10-comparator-1": "55bd71f21a02"}
T0 = 1704067200000                                      # 2024-01-01 00:00 UTC
M15 = TF_MS["15m"]
RULES = ["through", "touch"]


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value, **lifecycle):
    raw = copy.deepcopy(_raw(path))
    raw["lifecycle"][KEY] = value
    raw["lifecycle"].update(lifecycle)
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("n", [1, 2, 5, 20])
def test_runner_trail_swing_loads_from_the_lifecycle_block(n):
    r = parse_recipe(_with(_path("sweep_1h"), n))
    assert r.lifecycle.runner_trail_swing == n and isinstance(r.lifecycle.runner_trail_swing, int)
    assert r.lifecycle.max_hold_h == 36.0 and r.lifecycle.be_at_r is None and r.lifecycle.close_at_utc_h is None


def test_runner_trail_swing_is_keyword_only_and_defaults_to_off():
    lc = Lifecycle(expiry_h=24.0, max_hold_h=36.0, tp1_close_pct=50.0, move_sl_to_be=True, max_pending=6)
    assert lc.runner_trail_swing is None
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, 1.5).be_at_r == 1.5                 # positional order unchanged
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, None, 1.0).tp1_at_r == 1.0
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, runner_trail_swing=5).runner_trail_swing == 5
    with pytest.raises(TypeError):
        Lifecycle(24.0, 36.0, 50.0, True, 6, None, None, 5)
    names = [f.name for f in dataclasses.fields(Lifecycle)]
    assert KEY in names and names[-2:] == ["be_at_r", "tp1_at_r"]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_unset_runner_trail_swing_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.lifecycle.runner_trail_swing is None and null.lifecycle.runner_trail_swing is None
    assert recipe_hash(absent) == recipe_hash(null) == PORTED[name]
    assert diff_recipes(absent, null) == [] and absent.lifecycle == null.lifecycle


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(_path(name))) == PINNED_HASHES[name]


def test_the_request_bases_keep_their_hash():
    for name, h in BASE_HASHES.items():
        assert recipe_hash(load_recipe(_path(name))) == h
        assert recipe_hash(parse_recipe(_with(_path(name), None))) == h


def test_every_recipe_without_the_key_hashes_as_with_a_null_key():
    """Every recipes/*.yaml and recipes/gen/*.yaml that loads and does not set the key: a null key changes nothing."""
    n = 0
    for p in sorted(ROOT.glob("recipes/*.yaml")) + sorted(GEN.glob("*.yaml")):
        raw = _raw(p)
        if KEY in raw["lifecycle"]:
            continue
        try:
            r = parse_recipe(raw)
        except ValueError:                              # waits for another part request
            continue
        assert recipe_hash(parse_recipe(_with(p, None))) == recipe_hash(r), p.name
        n += 1
    assert n >= len(PINNED_HASHES)


@pytest.mark.parametrize("name", sorted(PORTED))
def test_set_runner_trail_swing_is_logic_for_the_hash_and_the_diff(name):
    base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), 5))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("lifecycle.runner_trail_swing", None, 5)]
    assert diff_recipes(r, base) == [("lifecycle.runner_trail_swing", 5, None)]
    assert recipe_hash(parse_recipe(_with(_path(name), 3))) not in (recipe_hash(r), recipe_hash(base))
    assert recipe_hash(parse_recipe(_with(_path(name), 5))) == recipe_hash(r)


@pytest.mark.parametrize("bad", [0, -1, -5])
def test_runner_trail_swing_below_1_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.runner_trail_swing: must be > 0"):
        parse_recipe(_with(_path("sweep_1h"), bad))


@pytest.mark.parametrize("bad", [True, False, 2.5, 5.0, "5", [5], {"n": 5}])
def test_non_integer_runner_trail_swing_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.runner_trail_swing: expected an integer"):
        parse_recipe(_with(_path("sweep_1h"), bad))


@pytest.mark.parametrize("bad, other", [(0, {"max_hold_h": 0}), (-1, {"tp1_close_pct": 0}),
                                        (True, {"max_pending": "x"}), (2.5, {"max_pending": "x"}),
                                        ("5", {"max_hold_h": "x"})])
def test_invalid_runner_trail_swing_is_listed_with_the_other_errors(bad, other):
    """A range error (0, -1) with another range error, a type error with another type error (a type error stops the
    block before the range checks)."""
    with pytest.raises(ValueError) as e:
        parse_recipe(_with(_path("sweep_1h"), bad, **other))
    assert "lifecycle.runner_trail_swing: " in str(e.value) and f"lifecycle.{next(iter(other))}: " in str(e.value)


def test_a_runner_needs_tp1_close_pct_below_100():
    with pytest.raises(ValueError, match=r"lifecycle\.runner_trail_swing: needs lifecycle\.tp1_close_pct < 100"):
        parse_recipe(_with(_path("sweep_1h"), 5, tp1_close_pct=100))
    raw = _with(_path("sweep_1h"), 5, tp1_close_pct=100, max_hold_h=0)
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "lifecycle.runner_trail_swing: needs" in str(e.value) and "lifecycle.max_hold_h" in str(e.value)
    assert parse_recipe(_with(_path("sweep_1h"), 5, tp1_close_pct=99.5)).lifecycle.tp1_close_pct == 99.5
    assert parse_recipe(_with(_path("sweep_1h"), None, tp1_close_pct=100)).lifecycle.tp1_close_pct == 100.0


def test_the_other_lifecycle_keys_stay_required():
    raw = _with(_path("sweep_1h"), 5)
    del raw["lifecycle"]["tp1_close_pct"]
    with pytest.raises(ValueError, match=r"lifecycle\.tp1_close_pct: missing key"):
        parse_recipe(raw)
    raw = _with(_path("sweep_1h"), 5)
    raw["lifecycle"]["runner_trail"] = 5
    with pytest.raises(ValueError, match=r"lifecycle\.runner_trail: unknown key"):
        parse_recipe(raw)


def test_runner_trail_swing_needs_no_extra_interval():
    base = load_recipe(_path("sweep_1h"))
    for tf in ("3m", "5m", "15m"):
        assert required_intervals(parse_recipe(_with(_path("sweep_1h"), 5)), tf) == required_intervals(base, tf)


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_the_key(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    r, base = load_recipe(path), load_recipe(_path(BASES[name]))
    assert r.lifecycle.runner_trail_swing == 5 and r.lifecycle.tp1_close_pct == 50.0
    assert recipe_hash(r) == recipe_hash(parse_recipe(_with(_path(BASES[name]), 5)))
    assert recipe_hash(r) != BASE_HASHES[BASES[name]]
    assert [d for d in diff_recipes(base, r) if d[0] != "name"] == [("lifecycle.runner_trail_swing", None, 5)]
    capsys.readouterr()
    assert main(["diff", str(_path(BASES[name])), str(path)]) == 0
    lines = capsys.readouterr().out.splitlines()[1:]
    assert [x for x in lines if not x.startswith("name:")] == ["lifecycle.runner_trail_swing: null -> 5"]


def test_both_request_recipes_validate_in_one_call():
    paths = [GEN / f"{name}.yaml" for name in sorted(BASES)]
    if not all(p.exists() for p in paths):
        pytest.skip("request recipes are not in this checkout")
    assert main(["validate", *map(str, paths)]) == 0


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), 5), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("sweep_1h")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["lifecycle.runner_trail_swing: null -> 5"]
    for bad in (0, -1, True, 2.5, "5"):
        p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), bad), sort_keys=False), encoding="utf-8")
        assert main(["validate", str(p)]) == 1, bad
    p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), 5, tp1_close_pct=100), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 1


# ---- swing levels --------------------------------------------------------------------------------------------------

# case A of the request (long, entry TF 15m): bars (high, low, close)
CASE_A = [(101.0, 99.8, 100.6), (100.8, 99.9, 100.3), (100.4, 99.7, 100.2), (102.4, 100.2, 102.1),
          (103.2, 101.6, 103.0), (103.6, 102.6, 103.4), (103.4, 101.2, 101.5), (102.8, 101.4, 102.6),
          (104.0, 102.4, 103.9), (106.5, 103.5, 106.2), (106.0, 101.0, 101.3)]
# its short mirror (prices 200 - x: high' = 200 - low, low' = 200 - high)
CASE_A_SHORT = [(100.2, 99.0, 99.4), (100.1, 99.2, 99.7), (100.3, 99.6, 99.8), (99.8, 97.6, 97.9),
                (98.4, 96.8, 97.0), (97.4, 96.4, 96.6), (98.8, 96.6, 98.5), (98.6, 97.2, 97.4), (97.6, 96.0, 96.1),
                (96.5, 93.5, 93.8), (99.0, 94.0, 98.7)]
# case B: a stale swing low above the close is skipped
CASE_B = [(105.0, 104.0, 104.5), (104.5, 103.5, 104.0), (104.0, 103.0, 103.5), (104.5, 103.4, 104.2),
          (104.6, 103.6, 104.0), (104.0, 101.5, 101.8), (101.9, 99.8, 100.5), (102.4, 100.4, 102.1),
          (102.6, 100.9, 101.2)]
NAN = math.nan


def _hl(bars):
    return np.array([b[0] for b in bars]), np.array([b[1] for b in bars])


def _same(a, b):
    return np.array_equal(np.asarray(a, dtype=float), np.asarray(b, dtype=float), equal_nan=True)


def _naive(high, low, n):
    """Reference: per bar i the most recent swing low / high j with j + n <= i (strict, j - n >= 0)."""
    m, out_lo, out_hi = len(low), [], []
    for i in range(m):
        lo = hi = NAN
        for j in range(0, i - n + 1):
            if j - n < 0:
                continue
            ks = [k for k in range(j - n, j + n + 1) if k != j]
            if all(low[j] < low[k] for k in ks):
                lo = low[j]
            if all(high[j] > high[k] for k in ks):
                hi = high[j]
        out_lo.append(lo)
        out_hi.append(hi)
    return np.array(out_lo, dtype=float), np.array(out_hi, dtype=float)


def test_case_a_swing_levels():
    lows, highs = swing_levels(*_hl(CASE_A), 2)
    assert _same(lows, [NAN] * 4 + [99.7] * 4 + [101.2] * 3)          # pivot 2 confirmed at 4, pivot 6 at 8
    s_lows, s_highs = swing_levels(*_hl(CASE_A_SHORT), 2)
    assert s_highs[8] == 98.8 and s_highs[4] == 100.3 and math.isnan(s_highs[3])
    assert _same(s_highs, [NAN] * 4 + [100.3] * 4 + [98.8] * 3)       # the mirror of the lows
    assert _same(lows, _naive(*_hl(CASE_A), 2)[0]) and _same(highs, _naive(*_hl(CASE_A), 2)[1])


def test_case_b_swing_levels():
    lows, _ = swing_levels(*_hl(CASE_B), 2)
    assert _same(lows, [NAN] * 4 + [103.0] * 4 + [99.8])               # pivot 2 confirmed at 4, pivot 6 at 8


def test_a_tie_is_no_swing():
    low = np.array([5.0, 4.0, 3.0, 3.0, 4.0, 5.0, 6.0])
    high = -low
    lows, highs = swing_levels(high, low, 1)
    assert np.isnan(lows).all() and np.isnan(highs).all()
    low = np.array([5.0, 4.0, 3.0, 3.5, 3.0, 5.0])
    lows, _ = swing_levels(-low, low, 1)
    assert _same(lows, [NAN, NAN, NAN, 3.0, 3.0, 3.0])                # pivot 2 at 3; pivot 4 (3.0 < 3.5, 5) at 5


def test_the_left_window_must_exist():
    low = np.array([3.0, 4.0, 5.0, 6.0, 7.0, 8.0])                      # bar 0 is the lowest but j - n < 0
    lows, _ = swing_levels(-low, low, 2)
    assert np.isnan(lows).all()
    low = np.array([4.0, 3.0, 5.0, 6.0, 7.0])                           # n = 1: bar 1 has bar 0 on its left
    lows, _ = swing_levels(-low, low, 1)
    assert _same(lows, [NAN, NAN, 3.0, 3.0, 3.0])


def test_confirmation_needs_n_closed_bars_on_the_right():
    low = np.array([5.0, 4.0, 3.0, 4.0, 5.0, 6.0])
    for n, want in ((1, [NAN, NAN, NAN, 3.0, 3.0, 3.0]), (2, [NAN, NAN, NAN, NAN, 3.0, 3.0])):
        assert _same(swing_levels(-low, low, n)[0], want)
    assert np.isnan(swing_levels(-low, low, 3)[0]).all()                # no bar has 3 bars on each side


def test_the_most_recent_swing_wins_even_when_it_is_further_away():
    low = np.array([9.0, 5.0, 9.0, 8.0, 7.0, 8.0, 9.0])
    lows, highs = swing_levels(-low, low, 1)
    assert _same(lows, [NAN, NAN, 5.0, 5.0, 5.0, 7.0, 7.0])           # pivot 1 (5), then pivot 4 (7)
    assert _same(highs, -lows)                                          # high = -low: the mirror
    high = np.array([1.0, 3.0, 2.0, 2.5, 2.0, 1.0])
    _, highs = swing_levels(high, -high, 1)
    assert _same(highs, [NAN, NAN, 3.0, 3.0, 2.5, 2.5])


def test_a_nan_bar_is_no_swing_and_its_neighbours_neither():
    low = np.array([5.0, NAN, 3.0, 4.0, 5.0, 4.5, 6.0])
    lows, _ = swing_levels(-low, low, 1)
    assert _same(lows, [NAN, NAN, NAN, NAN, NAN, NAN, 4.5])            # 3.0 has a NaN neighbour: no swing


def test_no_data_and_warm_up():
    for m in (0, 1, 2, 4):
        lows, highs = swing_levels(np.ones(m), np.ones(m), 2)
        assert len(lows) == len(highs) == m and np.isnan(lows).all() and np.isnan(highs).all()
        assert lows.dtype == float and highs.dtype == float


@pytest.mark.parametrize("n", [1, 2, 3, 5, 8])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_swing_levels_equal_the_naive_reference(n, seed):
    rng = np.random.default_rng(seed)
    close = 100 + np.round(np.cumsum(rng.normal(0, 1, 160)), 1)        # rounded: ties do occur
    high, low = close + np.round(rng.uniform(0, 1, 160), 1), close - np.round(rng.uniform(0, 1, 160), 1)
    lows, highs = swing_levels(high, low, n)
    want_lo, want_hi = _naive(high, low, n)
    assert _same(lows, want_lo) and _same(highs, want_hi)
    assert (~np.isnan(lows)).any() and (~np.isnan(highs)).any()


def test_inputs_are_not_mutated():
    high, low = _hl(CASE_A)
    h0, l0 = high.copy(), low.copy()
    swing_levels(high, low, 2)
    assert np.array_equal(high, h0) and np.array_equal(low, l0)


# ---- the stop move: trail ------------------------------------------------------------------------------------------

def _runner(d, sl_now):
    pos = Position(d, 100.0, 100.0 - 2 * d, 100.0 + 2 * d, 100.0 + 6 * d, T0)
    pos.tp1_hit, pos.sl_now = True, sl_now
    return pos


@pytest.mark.parametrize("level, close, want", [
    (101.0, 103.0, 101.0),           # tighter and below the close: moves
    (99.0, 103.0, 100.0),            # looser: never widens
    (100.0, 103.0, 100.0),           # not strictly tighter
    (103.0, 103.0, 100.0),           # at the close: not strictly on the profit side
    (104.0, 103.0, 100.0),           # above the close (a stale swing)
    (NAN, 103.0, 100.0)])            # no swing confirmed yet
def test_trail_long(level, close, want):
    pos = _runner(1, 100.0)
    trail(pos, level, close)
    assert pos.sl_now == want
    pos = _runner(-1, 100.0)                                            # the short mirror
    trail(pos, 200.0 - level, 200.0 - close)
    assert pos.sl_now == 200.0 - want


def test_trail_never_widens_over_a_sequence():
    pos = _runner(1, 100.0)
    for level, close, want in ((101.0, 102.0, 101.0), (100.5, 102.0, 101.0), (101.8, 101.9, 101.8),
                               (101.0, 103.0, 101.8), (102.5, 102.4, 101.8), (102.3, 102.4, 102.3)):
        trail(pos, level, close)
        assert pos.sl_now == want


def test_trail_touches_nothing_else():
    pos = _runner(1, 100.0)
    before = dataclasses.asdict(pos)
    trail(pos, 101.0, 103.0)
    after = dataclasses.asdict(pos)
    assert {k for k in before if before[k] != after[k]} == {"sl_now"}


# ---- positions.step with the key set -------------------------------------------------------------------------------

def _lc(runner=2, max_hold_h=1.0, tp1_close_pct=50.0, move_sl_to_be=True, close_at=None, be_at_r=None):
    return Lifecycle(expiry_h=24.0, max_hold_h=max_hold_h, tp1_close_pct=tp1_close_pct, move_sl_to_be=move_sl_to_be,
                     max_pending=6, be_at_r=be_at_r, close_at_utc_h=close_at, runner_trail_swing=runner)


def _t(k, t0=T0):
    return t0 + k * M15


def _pos(d=1, tp2=106.0, tp1=102.0):
    """Long entry 100, sl 98, tp1 102, tp2 106 (mirrored: 200 - x for a short) filled on bar 0 at T0."""
    m = (lambda x: x) if d == 1 else (lambda x: 200.0 - x)
    return Position(d, 100.0, m(98.0), m(tp1), tp2 if math.isnan(tp2) else m(tp2), T0)


def _bar(d, high, low, close):
    return (high, low, close) if d == 1 else (200.0 - low, 200.0 - high, 200.0 - close)


def _steps(pos, lc, bars, rule="through"):
    """Step ``bars`` (long-case (high, low, close), mirrored for a short) from the fill bar 0 on, without the trail;
    the index of the closing bar or None."""
    for k, b in enumerate(bars):
        if step(pos, *_bar(pos.dir, *b), _t(k), k == 0, lc, rule):
            return k
    return None


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("d", [1, -1])
def test_a_stop_on_the_fill_bar_is_sl(d, rule):
    pos = _pos(d)
    assert _steps(pos, _lc(), [(100.5, 97.9, 99.0)], rule) == 0
    assert (pos.why, pos.r, pos.tp1_hit) == ("SL", -1.0, False) and legs(pos, _lc()) == [(1.0, "taker")]


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("d", [1, -1])
def test_a_same_bar_stop_before_tp1_is_sl(d, rule):
    pos = _pos(d)
    assert _steps(pos, _lc(), [(100.5, 99.5, 100.0), (102.5, 97.5, 101.0)], rule) == 1
    assert (pos.why, pos.r, pos.tp1_hit) == ("SL", -1.0, False) and legs(pos, _lc()) == [(1.0, "taker")]


@pytest.mark.parametrize("d", [1, -1])
def test_after_tp1_a_stop_at_the_entry_is_trail(d):
    pos = _pos(d)
    assert _steps(pos, _lc(), [(100.5, 99.5, 100.0), (102.5, 100.5, 102.2), (101.0, 99.9, 100.2)]) == 2
    assert (pos.why, pos.r, pos.sl_now) == ("TRAIL", 0.5, 100.0)
    assert legs(pos, _lc()) == [(0.5, "maker"), (0.5, "taker")]


@pytest.mark.parametrize("d", [1, -1])
def test_after_tp1_tp2_does_not_close_the_runner(d):
    pos = _pos(d)
    bars = [(100.5, 99.5, 100.0), (102.5, 100.5, 102.2), (106.5, 102.0, 106.2), (107.0, 104.0, 106.8)]
    assert _steps(pos, _lc(max_hold_h=36.0), bars) is None and pos.tp1_hit and pos.r is None
    assert _steps(_pos(d), _lc(runner=None, max_hold_h=36.0), bars) == 2          # control: TP2 without the key


@pytest.mark.parametrize("d", [1, -1])
def test_after_tp1_max_hold_does_not_close_the_runner(d):
    pos = _pos(d)
    bars = [(100.5, 99.5, 100.0), (102.5, 100.5, 102.2)] + [(103.0, 101.0, 102.0)] * 40
    assert _steps(pos, _lc(max_hold_h=1.0), bars) is None and pos.r is None      # 40 bars = 10 h > 1 h
    off = _pos(d)
    assert _steps(off, _lc(runner=None, max_hold_h=1.0), bars) == 4 and off.why == "MAX_HOLD"


@pytest.mark.parametrize("d", [1, -1])
def test_before_tp1_max_hold_still_closes(d):
    pos = _pos(d)
    assert _steps(pos, _lc(max_hold_h=1.0), [(100.5, 99.5, 100.0)] + [(101.0, 99.5, 101.0)] * 6) == 4
    assert (pos.why, pos.r, legs(pos, _lc())) == ("MAX_HOLD", 0.5, [(1.0, "taker")])


@pytest.mark.parametrize("d", [1, -1])
def test_after_tp1_the_clock_exit_still_applies(d):
    lc = _lc(max_hold_h=36.0, close_at=1)                                 # deadline 01:00 = bar 4
    pos = _pos(d)
    bars = [(100.5, 99.5, 100.0), (102.5, 100.5, 102.2), (103.0, 101.0, 102.0), (103.0, 101.0, 102.0),
            (103.5, 101.0, 103.0)]
    assert _steps(pos, lc, bars) == 4 and pos.why == "SESSION_END"
    assert pos.r == pytest.approx(0.5 * 1.0 + 0.5 * 1.5) and legs(pos, lc) == [(0.5, "maker"), (0.5, "taker")]


@pytest.mark.parametrize("d", [1, -1])
def test_single_target_keeps_a_runner(d):
    pos = _pos(d, tp2=NAN)
    bars = [(100.5, 99.5, 100.0), (102.5, 100.5, 102.2), (101.0, 99.9, 100.2)]
    assert _steps(pos, _lc(), bars) == 2 and (pos.why, pos.r) == ("TRAIL", 0.5)
    assert legs(pos, _lc()) == [(0.5, "maker"), (0.5, "taker")] and math.isnan(pos.tp2)
    off = _pos(d, tp2=NAN)
    assert _steps(off, _lc(runner=None), bars) == 1 and (off.why, off.r) == ("TP1", 1.0)
    assert legs(off, _lc(runner=None)) == [(1.0, "maker")]


@pytest.mark.parametrize("pct", [25.0, 75.0])
def test_w1_is_tp1_close_pct_in_step_and_legs(pct):
    lc = _lc(tp1_close_pct=pct)
    for tp2 in (106.0, NAN):
        pos = _pos(1, tp2=tp2)
        pos_bars = [(100.5, 99.5, 100.0), (102.5, 100.5, 102.2), (101.0, 99.9, 100.2)]
        assert _steps(pos, lc, pos_bars) == 2 and pos.why == "TRAIL"
        assert pos.r == pytest.approx(pct / 100.0 * 1.0) and legs(pos, lc) == [(pct / 100.0, "maker"),
                                                                                  (1.0 - pct / 100.0, "taker")]


def test_without_move_sl_to_be_the_runner_keeps_the_original_stop_and_exits_trail():
    lc = _lc(move_sl_to_be=False)
    pos = _pos(1)
    assert _steps(pos, lc, [(100.5, 99.5, 100.0), (102.5, 100.5, 102.2), (101.0, 97.9, 98.2)]) == 2
    assert (pos.why, pos.r, pos.sl_now) == ("TRAIL", 0.0, 98.0) and legs(pos, lc) == [(0.5, "maker"), (0.5, "taker")]


def test_be_armed_then_tp1_keeps_the_stop_at_the_entry_and_exits_trail():
    lc = _lc(move_sl_to_be=False, be_at_r=0.5, max_hold_h=36.0)
    pos = _pos(1)
    bars = [(100.5, 99.5, 100.0), (101.5, 100.5, 101.0), (102.5, 100.5, 102.2), (101.0, 99.9, 100.2)]
    assert _steps(pos, lc, bars) == 3 and pos.be_armed and (pos.why, pos.r) == ("TRAIL", 0.5)


def test_a_be_exit_before_tp1_is_still_be():
    lc = _lc(be_at_r=0.5, max_hold_h=36.0)
    pos = _pos(1)
    assert _steps(pos, lc, [(100.5, 99.5, 100.0), (101.5, 100.5, 101.0), (101.0, 99.9, 100.2)]) == 2
    assert (pos.why, pos.r, legs(pos, lc)) == ("BE", 0.0, [(1.0, "taker")])


# ---- the hook: core._Run.run on a stub chart -----------------------------------------------------------------------

def _stub_run(bars, cands, lc, rule="through", t0=T0):
    """``core._Run.run`` on 15m entry bars from ``t0`` with ``bars`` [(high, low, close)] and resting ``cands``."""
    run = object.__new__(core._Run)
    h, l, c = (np.array([b[k] for b in bars], dtype=float) for k in range(3))
    run.r, run.rule = SimpleNamespace(lifecycle=lc), rule
    run.ch = SimpleNamespace(t=np.array([_t(k, t0) for k in range(len(bars))], dtype=np.int64), h=h, l=l, c=c)
    run.bias, run.kronos, run.targets, run.session = None, None, None, None
    run.entry_ms, run.setups, run.funnel = M15, [], Counter()
    run.expiry, run.window = 1e9, 0.0
    run.cands, run.pending, run.events = list(cands), [], []
    return run.run("TESTUSDT")


def _case(bars, d, limit, sl, tp1, tp2, lc, created=1, t0=T0, rule="through"):
    """A limit armed on bar ``created`` (it rests from the next bar)."""
    return _stub_run(bars, [Cand(d, 0, limit, sl, tp1, tp2, created, "break_window_ob_bb")], lc, rule, t0)


def _case_a(lc, d=1, tp1=102.0, tp2=106.0, bars=None):
    if d == 1:
        return _case(CASE_A if bars is None else bars, 1, 100.0, 98.0, tp1, tp2, lc)
    return _case(CASE_A_SHORT if bars is None else bars, -1, 100.0, 102.0, 200.0 - tp1,
                 tp2 if math.isnan(tp2) else 200.0 - tp2, lc)


def test_the_short_case_is_the_mirror_of_the_long_case():
    for a, s in zip(CASE_A, CASE_A_SHORT):
        assert s == pytest.approx((200.0 - a[1], 200.0 - a[0], 200.0 - a[2]))


@pytest.mark.parametrize("d", [1, -1])
def test_case_a_trails_the_last_swing_and_exits_trail(d):
    res = _case_a(_lc(), d)
    (tr,) = res.trades
    assert (tr.dir, tr.open_t, tr.close_t, tr.bars_held, tr.why) == (d, _t(2), _t(10), 8, "TRAIL")
    assert tr.r == pytest.approx(0.8) and tr.legs == [(0.5, "maker"), (0.5, "taker")]
    assert (tr.entry, tr.sl, tr.tp1, tr.tp2) == (100.0, 100.0 - 2 * d, 100.0 + 2 * d, 100.0 + 6 * d)  # tp2 recorded


@pytest.mark.parametrize("d", [1, -1])
def test_case_a_without_the_key_exits_max_hold_at_bar_6(d):
    res = _case_a(_lc(runner=None), d)
    (tr,) = res.trades
    assert (tr.close_t, tr.bars_held, tr.why) == (_t(6), 4, "MAX_HOLD")
    assert tr.r == pytest.approx(0.875) and tr.legs == [(0.5, "maker"), (0.5, "taker")]


def test_case_a_stop_path(monkeypatch):
    """At the close of the TP1 bar 3 and of bars 4 .. 9: the level offered and the stop after it."""
    log = []
    real = core.trail

    def spy(pos, level, close):
        real(pos, level, close)
        log.append((level, pos.sl_now))

    monkeypatch.setattr(core, "trail", spy)
    _case_a(_lc())
    assert len(log) == 7 and math.isnan(log[0][0]) and log[0][1] == 100.0          # bar 3: no swing yet, BE stop
    assert log[1:] == [(99.7, 100.0)] * 4 + [(101.2, 101.2)] * 2                   # 99.7 < 100 kept; 101.2 from bar 9


@pytest.mark.parametrize("d", [1, -1])
def test_case_a_single_target_is_not_closed_at_tp1(d):
    res = _case_a(_lc(), d, tp2=NAN)
    (tr,) = res.trades
    assert (tr.close_t, tr.why, tr.legs) == (_t(10), "TRAIL", [(0.5, "maker"), (0.5, "taker")])
    assert tr.r == pytest.approx(0.8) and math.isnan(tr.tp2)
    (off,) = _case_a(_lc(runner=None), d, tp2=NAN).trades
    assert (off.close_t, off.why, off.r, off.legs) == (_t(3), "TP1", 1.0, [(1.0, "maker")])


@pytest.mark.parametrize("d", [1, -1])
def test_case_a_before_tp1_nothing_changes(d):
    on, off = _case_a(_lc(), d, tp1=110.0), _case_a(_lc(runner=None), d, tp1=110.0)
    (tr,) = on.trades
    assert (tr.close_t, tr.why, tr.legs) == (_t(6), "MAX_HOLD", [(1.0, "taker")]) and tr.r == pytest.approx(0.75)
    assert on.trades == off.trades and on.events == off.events and on.funnel == off.funnel


@pytest.mark.parametrize("d", [1, -1])
def test_engine_stops_on_the_fill_bar_and_same_bar_as_sl(d):
    bars = [_bar(d, *b) for b in CASE_A[:2]] + [_bar(d, 100.4, 97.9, 99.0)]
    (tr,) = _case(bars, d, 100.0, 100.0 - 2 * d, 100.0 + 2 * d, 100.0 + 6 * d, _lc()).trades
    assert (tr.close_t, tr.why, tr.r, tr.bars_held) == (_t(2), "SL", -1.0, 0)
    bars = [_bar(d, *b) for b in CASE_A[:3]] + [_bar(d, 102.4, 97.9, 100.0)]
    (tr,) = _case(bars, d, 100.0, 100.0 - 2 * d, 100.0 + 2 * d, 100.0 + 6 * d, _lc()).trades
    assert (tr.close_t, tr.why, tr.r, tr.legs) == (_t(3), "SL", -1.0, [(1.0, "taker")])


@pytest.mark.parametrize("d", [1, -1])
def test_case_b_skips_a_stale_swing_above_the_close(d, monkeypatch):
    log = []
    real = core.trail

    def spy(pos, level, close):
        real(pos, level, close)
        log.append((level, pos.sl_now))

    monkeypatch.setattr(core, "trail", spy)
    bars = [_bar(d, *b) for b in CASE_B]
    res = _case(bars, d, 100.0, 100.0 - 2 * d, 100.0 + 2 * d, 100.0 + 6 * d, _lc(max_hold_h=36.0), created=5)
    assert res.trades == [] and [e["kind"] for e in res.events] == ["FILLED", "TP1"]
    assert [e["t"] for e in res.events] == [_t(6), _t(7)] and res.events[1]["sl"] == 100.0
    m = (lambda x: x) if d == 1 else (lambda x: 200.0 - x)
    assert log == [(m(103.0), 100.0), (m(99.8), 100.0)]                  # bar 7: 103.0 >= close 102.1; bar 8: < 100


def test_events_and_funnel():
    res = _case_a(_lc())
    assert [(e["kind"], e["t"]) for e in res.events] == [("FILLED", _t(2)), ("TP1", _t(3)), ("CLOSED", _t(10))]
    assert res.events[1]["sl"] == 100.0 and res.events[1]["tp1"] == 102.0
    closed = res.events[2]
    assert (closed["why"], closed["close_t"], closed["tp2"]) == ("TRAIL", _t(10), 106.0)
    assert closed["r"] == pytest.approx(0.8) and closed["legs"] == [[0.5, "maker"], [0.5, "taker"]]
    assert {k: v for k, v in res.funnel.items() if v} == {"FILLED": 1}              # no funnel key of its own


def test_a_fill_while_the_runner_is_open_is_skipped():
    def cands():                                                                  # fresh: a run consumes them
        return [Cand(1, 0, 100.0, 98.0, 102.0, 106.0, 1, "break_window_ob_bb"),
                Cand(1, 1, 101.5, 99.0, 104.0, 108.0, 7, "break_window_ob_bb")]    # the second rests from bar 8

    bars = CASE_A[:8] + [(104.0, 101.4, 103.9)] + CASE_A[9:]                       # bar 8 low 101.4 < 101.5: fill
    res = _stub_run(bars, cands(), _lc())
    assert res.funnel["FILLED"] == 2 and res.funnel["SKIPPED"] == 1                # the runner holds the symbol
    assert [e["kind"] for e in res.events] == ["FILLED", "TP1", "CANCELLED", "CLOSED"]   # plan D: SKIPPED is logged
    assert res.events[2]["reason"] == "SKIPPED" and res.events[2]["limit"] == 101.5
    (tr,) = res.trades
    assert (tr.close_t, tr.why) == (_t(10), "TRAIL") and tr.r == pytest.approx(0.8)
    off = _stub_run(bars, cands(), _lc(runner=None))                               # closed at bar 6: bar 8 fills
    assert [e["kind"] for e in off.events] == ["FILLED", "TP1", "CLOSED"] * 2 and off.funnel["SKIPPED"] == 0
    assert [(x.why, x.close_t) for x in off.trades] == [("MAX_HOLD", _t(6)), ("BE", _t(10))]


def _other_long(open_k, close_k):
    t = Trade("BBBUSDT", 1, _t(open_k), _t(close_k), 100.0, 98.0, 102.0, NAN, 1.0, "TP1", [(1.0, "maker")],
              "break_window_ob_bb", -0.1, 1.0, close_k - open_k, 0, 0)
    return SymbolResult([t], {"FILLED": 1}, [{"kind": "FILLED", "t": t.open_t, "dir": 1, "open_t": t.open_t,
                                              "entry": 100.0, "sl": 98.0, "tp1": 102.0, "tp2": None,
                                              "src": "break_window_ob_bb"}, {"kind": "CLOSED", "t": t.close_t,
                                                                              **t.to_dict()}])


def test_a_runner_open_at_the_last_bar_holds_its_same_direction_slot():
    res = _case_a(_lc(), bars=CASE_A[:10])                                         # the data ends before bar 10
    assert res.trades == [] and [e["kind"] for e in res.events] == ["FILLED", "TP1"]
    assert [e["open_t"] for e in still_open(res.events)] == [_t(2)]
    out = cap_same_dir({"AAAUSDT": res, "BBBUSDT": _other_long(8, 9)}, 1)
    assert out["BBBUSDT"].trades == [] and out["BBBUSDT"].funnel[CONCENTRATED] == 1
    assert CONCENTRATED not in out["AAAUSDT"].funnel
    off = _case_a(_lc(runner=None), bars=CASE_A[:10])                              # closed at bar 6 by max hold
    out = cap_same_dir({"AAAUSDT": off, "BBBUSDT": _other_long(8, 9)}, 1)
    assert len(out["BBBUSDT"].trades) == 1 and CONCENTRATED not in out["BBBUSDT"].funnel


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(_path(BASES["e3-i3-e2-trade-mgmt-1"]), 5))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, "15m", "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf="15m"), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", sorted(PORTED))
def test_null_runner_trail_swing_runs_as_the_recipe_without_the_key(name, symbol):
    base, off = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events


# (recipe, entry TF): the request recipes (from their bases) at 15m and denser ported recipes with the key 5
ENGINE = [(BASES["e3-i3-e2-trade-mgmt-1"], "15m"), (BASES["e3-i3-e2-trade-mgmt-2"], "15m"), ("sweep_1h", "15m"),
          ("pin_fvg_ce", "5m")]


def _engine_recipes(name, n=5):
    return parse_recipe(_with(_path(name), n)), load_recipe(_path(name))


def _trail_log(monkeypatch, rec, cfg, data, symbol):
    """Trades and the stop-move log [(open time of the bar, position open_t, dir, new stop)] of one run."""
    log = []
    with monkeypatch.context() as m:
        real = core.trail

        def spy(pos, level, close):
            was = pos.sl_now
            real(pos, level, close)
            if pos.sl_now != was:
                log.append((int(spy.t), int(pos.open_t), int(pos.dir), float(pos.sl_now)))

        real_step = core.step

        def step_spy(pos, high, low, close, t, fill_bar, lc, rule):
            spy.t = t
            return real_step(pos, high, low, close, t, fill_bar, lc, rule)

        m.setattr(core, "trail", spy)
        m.setattr(core, "step", step_spy)
        res = run_symbol(rec, cfg, data, symbol)
    return res, log


def _without_skipped(funnel):
    return {k: v for k, v in funnel.items() if k != "SKIPPED"}


@pytest.mark.parametrize("name, tf", ENGINE)
def test_runner_exits_follow_the_rule_and_arming_is_unchanged(name, tf, monkeypatch):
    on, off = _engine_recipes(name)
    cfg = RunConfig(entry_tf=tf)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(on, tf, symbol)
        a = run_symbol(off, cfg, data, symbol)
        b, log = _trail_log(monkeypatch, on, cfg, data, symbol)
        assert _without_skipped(b.funnel) == _without_skipped(a.funnel), symbol        # not a veto
        assert {e["kind"] for e in b.events} <= {"ARMED", "FILLED", "TP1", "CLOSED", "CANCELLED"}, symbol
        assert not any(x.why == "TRAIL" for x in a.trades), symbol
        tp1_events = {(e["open_t"], e["dir"]): e for e in b.events if e["kind"] == "TP1"}
        for x in b.trades:
            assert x.why not in ("TP1", "TP2"), (symbol, x)                             # tp1_close_pct 50: a runner
            if len(x.legs) == 1:                                                        # never reached TP1
                assert x.legs == [(1.0, "taker")] and x.why in ("SL", "BE", "MAX_HOLD"), (symbol, x)
                refs = [_key(y) for y in a.trades if (y.open_t, y.dir, y.entry, y.sl) == (x.open_t, x.dir, x.entry,
                                                                                         x.sl)]
                if refs:
                    assert _key(x) in refs, (symbol, x)                                 # the same exit as today
                    seen["same_pre_tp1"] += 1
                continue
            assert x.why == "TRAIL" and x.legs == [(0.5, "maker"), (0.5, "taker")], (symbol, x)
            risk = abs(x.entry - x.sl)
            r1 = (x.tp1 - x.entry) * x.dir / risk
            moves = [s for t, o, d, s in log if (o, d) == (x.open_t, x.dir) and t < x.close_t]
            stop = moves[-1] if moves else tp1_events[(x.open_t, x.dir)]["sl"]
            assert moves or stop == x.entry, (symbol, x)                                # move_sl_to_be: BE
            assert x.r == pytest.approx(0.5 * r1 + 0.5 * (stop - x.entry) * x.dir / risk), (symbol, x)
            assert all((s - x.entry) * x.dir > 0 for s in moves), (symbol, x)          # never looser than BE
            assert moves == sorted(moves, reverse=x.dir == -1), (symbol, x)            # tighten only
            seen["trail"] += 1
            seen["trailed"] += bool(moves)
        seen["trades"] += len(b.trades)
    assert seen["trades"] > 0, seen
    if name in ("sweep_1h", "pin_fvg_ce"):
        assert seen["trail"] > 0 and seen["trailed"] > 0 and seen["same_pre_tp1"] > 0, seen


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per (recipe, entry TF) and fixture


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


@pytest.mark.parametrize("tf", ["15m", "5m"])
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_swing_levels_do_not_depend_on_later_bars(symbol, tf):
    df = pd.read_parquet(DATA / f"{symbol}_{tf}.parquet")
    t = df.index.to_numpy(dtype=np.int64)
    high, low = df["high"].to_numpy(dtype=float), df["low"].to_numpy(dtype=float)
    for n in (2, 5):
        full_lo, full_hi = swing_levels(high, low, n)
        assert (~np.isnan(full_lo)).any() and (~np.isnan(full_hi)).any()
        cuts = np.linspace(len(t) // 10, len(t) - 2, 4 * CUTS).astype(int)
        for k in cuts:
            part = _truncate({tf: df}, int(t[k]) + TF_MS[tf])[tf]
            assert len(part) == k + 1
            lo, hi = swing_levels(part["high"].to_numpy(dtype=float), part["low"].to_numpy(dtype=float), n)
            assert _same(lo, full_lo[:k + 1]) and _same(hi, full_hi[:k + 1]), (n, k)


LOOKAHEAD = [(BASES["e3-i3-e2-trade-mgmt-1"], "15m"), ("sweep_1h", "15m"), ("pin_fvg_ce", "5m")]


@pytest.mark.parametrize("name, tf", LOOKAHEAD)
def test_runner_exits_and_stop_moves_do_not_depend_on_later_bars(name, tf, monkeypatch):
    """Cuts on TRAIL exit bars, stop-move bars, the bar before each and a grid: every trade closed by the cut and every
    stop move up to it are unchanged, and none closes after it."""
    rec, cfg = _engine_recipes(name)[0], RunConfig(entry_tf=tf)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        res, log = _trail_log(monkeypatch, rec, cfg, data, symbol)
        exits = [int(np.searchsorted(t, x.close_t)) for x in res.trades if x.why == "TRAIL"]
        moves = [int(np.searchsorted(t, a[0])) for a in log]
        decided = {*exits, *(k - 1 for k in exits), *moves, *(k - 1 for k in moves)}
        cuts = _cut_bars(sorted(k for k in decided if 0 <= k <= len(t) - 2), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            tk = int(t[k])
            part, part_log = _trail_log(monkeypatch, rec, cfg, _truncate(data, tk + TF_MS[tf]), symbol)
            assert [_key(x) for x in part.trades] == [_key(x) for x in res.trades if x.close_t <= tk], (symbol, k)
            assert part_log == [a for a in log if a[0] <= tk], (symbol, k)
            seen["trail_on_cut"] += sum(x.why == "TRAIL" and x.close_t == tk for x in part.trades)
            seen["move_on_cut"] += sum(a[0] == tk for a in part_log)
            seen["trail_before_cut"] += sum(x.why == "TRAIL" for x in part.trades)
    if name != BASES["e3-i3-e2-trade-mgmt-1"]:
        assert seen["trail_on_cut"] > 0 and seen["move_on_cut"] > 0 and seen["trail_before_cut"] > 0, seen
