"""Part ``lifecycle.be_long_at_r`` (H-e3-i10-15m-1, e2-trade-mgmt): ``lifecycle.be_at_r``'s break-even for LONG
positions only.

Schema: a number > 0 (bool and strings rejected); absent / null = off and left out of ``recipe_hash`` (every existing
hash unchanged, among them e2-i8-e3-guardian-2 = 11d3c1a03c8b); keyword-only, declared before ``be_at_r`` so the
positional ``Lifecycle`` order is kept. ``_consistency`` rejects it together with ``lifecycle.be_at_r``.

Rule (``positions.step``, at be_at_r's place: after the stop check, the fill-bar return, TP1, TP2, the clock exit and
max hold): a long (dir 1) still-open position without TP1 whose closed non-fill bar trades
(high - entry) / risk >= be_long_at_r (original risk, as ``excursion``'s mfe) is armed and its stop moves to the entry
(tightening only) from the next bar's stop check on. Shorts never arm. Downstream exactly be_at_r's path: a stop while
armed is why ``BE`` (r 0.0 before TP1, one taker leg); a later TP1 keeps the stop at the entry. No funnel key. The
live executor refuses a recipe that sets it (``u2algo.exec.executor.UNSUPPORTED``)."""
import copy
import dataclasses
import math
import random
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.__main__ import main
from u2algo.engine import core
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.engine.positions import HOUR_MS, Position, legs, step
from u2algo.exec.executor import UNSUPPORTED, Executor
from u2algo.recipe import Lifecycle, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KEY = "be_long_at_r"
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
    "gen/e3-i2-e3-guardian-1": "b6f96b31d61a", "gen/e3-i3-comparator-3": "79ee0aaec9e7",
    "gen/e3-i3-e2-trade-mgmt-1": "df8f5fe7ddfb", "gen/e3-i3-e2-trade-mgmt-2": "d5f451138281",
    "gen/e3-i3-s2-levels-1": "79cb16e16a15", "gen/e3-i3-s2-levels-2": "1f8e11ca4105",
    "gen/e3-i4-c1-patterns-1": "5de3da49f56a", "gen/e3-i4-comparator-2": "e5363f5ed659",
    "gen/e3-i4-comparator-3": "021587e0465f", "gen/e3-i4-e1-sizing-1": "34ee57dc56eb",
    "gen/e3-i4-e3-guardian-1": "15970d875d52", "gen/e3-i4-e3-guardian-2": "25b921c8ad31",
    "gen/e3-i5-c2-fvg-ob-1": "d1d861064fe4", "gen/e3-i5-c2-fvg-ob-2": "9a0bfb7ecd1d",
    "gen/e3-i5-comparator-3": "9a6b97884dc4", "gen/e3-i5-e3-guardian-1": "db5bb15bd9c9",
    "gen/e3-i5-e3-guardian-2": "52e4f0d2842a", "gen/e3-i5-s1-structure-1": "4e353e188fa5",
    "gen/e3-i5-s1-structure-2": "d8fbca9f3ebe", "gen/e3-i6-c1-patterns-1": "b499635f9c8d",
    "gen/e3-i6-c1-patterns-2": "37a61927b75b", "gen/e3-i6-comparator-3": "3f14e2a7ff44",
    "gen/e3-i6-e2-trade-mgmt-1": "da7d28d379dc", "gen/e3-i6-e2-trade-mgmt-2": "c4403d3bf499",
    "gen/e3-i6-s3-regime-1": "9fcd6e5f4fe2", "gen/e3-i6-s3-regime-2": "6cbea4b81ee0",
    "gen/e3-i7-c3-po3-1": "ae9bd3ae4723", "gen/e3-i7-s1-structure-1": "6632a5990d22",
    "gen/e3-i7-s2-levels-1": "11b6d93b56fc", "gen/e3-i8-c1-patterns-1": "5b1c665b7f49",
    "gen/e3-i8-c1-patterns-2": "8c6ec712f5b1", "gen/e3-i8-comparator-1": "4811fe2a1d7e",
    "gen/e3-i8-e1-sizing-1": "efa99b459270", "gen/e3-i8-e1-sizing-2": "7d25efd275f0",
    "gen/e3-i8-e2-trade-mgmt-1": "494fcc73123d", "gen/e3-i8-e2-trade-mgmt-2": "c97623c6b2ff",
    "gen/e3-i9-e1-sizing-1": "60ea7a12a530", "gen/e3-i9-e2-trade-mgmt-1": "f4df1d5534bd",
    "gen/e3-i9-e3-guardian-1": "ade335075b5e", "gen/e3-i9-e3-guardian-2": "5ca40256d4e5",
    "pin_fvg_ce": "afa1e4be0f4b", "pin_fvg_touch": "4576b9ac17f4", "sweep_1h": "3232a3fd1675",
    "wick_4h": "2f7ff8bf04e4"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
BASE, BASE_HASH = "gen/e2-i8-e3-guardian-2", "11d3c1a03c8b"
REQUEST = "e3-i10-e2-trade-mgmt-1"                      # = BASE + lifecycle.be_long_at_r 0.5
RULES = ["touch", "through"]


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

@pytest.mark.parametrize("value, want", [(0.5, 0.5), (1, 1.0), (0.25, 0.25), (3.0, 3.0)])
def test_be_long_at_r_loads_from_the_lifecycle_block(value, want):
    r = parse_recipe(_with(_path(BASE), value))
    assert r.lifecycle.be_long_at_r == want and isinstance(r.lifecycle.be_long_at_r, float)
    assert r.lifecycle.be_at_r is None and r.lifecycle.move_sl_to_be is True and r.lifecycle.max_hold_h == 36.0


def test_be_long_at_r_is_keyword_only_and_defaults_to_off():
    lc = Lifecycle(expiry_h=24.0, max_hold_h=36.0, tp1_close_pct=50.0, move_sl_to_be=True, max_pending=6)
    assert lc.be_long_at_r is None
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, 1.5).be_at_r == 1.5                 # positional order unchanged
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, None, 1.0).tp1_at_r == 1.0
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, be_long_at_r=0.5).be_long_at_r == 0.5
    with pytest.raises(TypeError):
        Lifecycle(24.0, 36.0, 50.0, True, 6, None, None, 0.5)
    names = [f.name for f in dataclasses.fields(Lifecycle)]
    assert KEY in names and names[-2:] == ["be_at_r", "tp1_at_r"]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_unset_be_long_at_r_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.lifecycle.be_long_at_r is None and null.lifecycle.be_long_at_r is None
    assert recipe_hash(absent) == recipe_hash(null) == PORTED[name]
    assert diff_recipes(absent, null) == [] and absent.lifecycle == null.lifecycle


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(_path(name))) == PINNED_HASHES[name]


def test_the_request_base_keeps_its_hash():
    assert recipe_hash(load_recipe(_path(BASE))) == BASE_HASH
    assert recipe_hash(parse_recipe(_with(_path(BASE), None))) == BASE_HASH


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


@pytest.mark.parametrize("name", sorted(PORTED) + [BASE])
def test_set_be_long_at_r_is_logic_for_the_hash_and_the_diff(name):
    base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), 0.5))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("lifecycle.be_long_at_r", None, 0.5)]
    assert diff_recipes(r, base) == [("lifecycle.be_long_at_r", 0.5, None)]
    assert recipe_hash(parse_recipe(_with(_path(name), 1.0))) not in (recipe_hash(r), recipe_hash(base))
    assert recipe_hash(parse_recipe(_with(_path(name), 0.5))) == recipe_hash(r)


def test_be_long_at_r_and_be_at_r_hash_apart():
    """Same threshold, different scope: two different logics."""
    long_only = parse_recipe(_with(_path(BASE), 0.5))
    both = parse_recipe(_with(_path(BASE), None, be_at_r=0.5))
    assert recipe_hash(long_only) != recipe_hash(both)
    assert diff_recipes(both, long_only) == [("lifecycle.be_at_r", 0.5, None), ("lifecycle.be_long_at_r", None, 0.5)]


@pytest.mark.parametrize("bad", [0, 0.0, -0.5, -1])
def test_non_positive_be_long_at_r_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.be_long_at_r: must be > 0"):
        parse_recipe(_with(_path(BASE), bad))


@pytest.mark.parametrize("bad", [True, False, "0.5", "x", [0.5], {"r": 0.5}])
def test_non_number_be_long_at_r_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.be_long_at_r: expected a number"):
        parse_recipe(_with(_path(BASE), bad))


@pytest.mark.parametrize("long_r, be_r", [(0.5, 0.5), (0.5, 1.0), (2.0, 0.3)])
def test_be_long_at_r_with_be_at_r_rejected_naming_both_keys(long_r, be_r):
    with pytest.raises(ValueError) as e:
        parse_recipe(_with(_path(BASE), long_r, be_at_r=be_r))
    msg = [x for x in str(e.value).splitlines() if "lifecycle.be_long_at_r" in x]
    assert len(msg) == 1 and "lifecycle.be_at_r" in msg[0], str(e.value)


def test_either_key_alone_or_neither_loads():
    assert parse_recipe(_with(_path(BASE), 0.5, be_at_r=None)).lifecycle.be_long_at_r == 0.5
    r = parse_recipe(_with(_path(BASE), None, be_at_r=0.5))
    assert (r.lifecycle.be_at_r, r.lifecycle.be_long_at_r) == (0.5, None)
    r = parse_recipe(_with(_path(BASE), None, be_at_r=None))
    assert (r.lifecycle.be_at_r, r.lifecycle.be_long_at_r) == (None, None)


@pytest.mark.parametrize("bad, other", [(0, {"max_hold_h": 0}), (-0.5, {"tp1_close_pct": 0}),
                                        (True, {"max_pending": "x"}), ("0.5", {"max_hold_h": "x"})])
def test_invalid_be_long_at_r_is_listed_with_the_other_errors(bad, other):
    with pytest.raises(ValueError) as e:
        parse_recipe(_with(_path(BASE), bad, **other))
    assert "lifecycle.be_long_at_r: " in str(e.value) and f"lifecycle.{next(iter(other))}: " in str(e.value)


def test_the_other_lifecycle_keys_stay_required():
    raw = _with(_path(BASE), 0.5)
    del raw["lifecycle"]["move_sl_to_be"]
    with pytest.raises(ValueError, match=r"lifecycle\.move_sl_to_be: missing key"):
        parse_recipe(raw)
    raw = _with(_path(BASE), 0.5)
    raw["lifecycle"]["be_long"] = 0.5
    with pytest.raises(ValueError, match=r"lifecycle\.be_long: unknown key"):
        parse_recipe(raw)


def test_be_long_at_r_needs_no_extra_interval():
    base = load_recipe(_path(BASE))
    for tf in ("3m", "5m", "15m"):
        assert required_intervals(parse_recipe(_with(_path(BASE), 0.5)), tf) == required_intervals(base, tf)


def test_request_recipe_validates_and_differs_from_its_base_only_by_the_key(capsys):
    path = GEN / f"{REQUEST}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    r, base = load_recipe(path), load_recipe(_path(BASE))
    assert r.lifecycle.be_long_at_r == 0.5 and r.lifecycle.be_at_r is None
    assert recipe_hash(r) == recipe_hash(parse_recipe(_with(_path(BASE), 0.5))) != BASE_HASH
    assert diff_recipes(base, r) == [("lifecycle.be_long_at_r", None, 0.5), ("name", base.name, REQUEST)]
    capsys.readouterr()
    assert main(["diff", str(_path(BASE)), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["lifecycle.be_long_at_r: null -> 0.5",
                                                        f'name: "{base.name}" -> "{REQUEST}"']


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "e2-i8-e3-guardian-2.yaml"           # validate wants name == file stem
    p.write_text(yaml.safe_dump(_with(_path(BASE), 0.5), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path(BASE)), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["lifecycle.be_long_at_r: null -> 0.5"]
    for bad in (0, -0.5, True, "0.5"):
        p.write_text(yaml.safe_dump(_with(_path(BASE), bad), sort_keys=False), encoding="utf-8")
        assert main(["validate", str(p)]) == 1, bad
    p.write_text(yaml.safe_dump(_with(_path(BASE), 0.5, be_at_r=0.5), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 1


# ---- the executor --------------------------------------------------------------------------------------------------

def test_the_executor_refuses_a_recipe_that_sets_be_long_at_r():
    assert KEY in UNSUPPORTED
    on = parse_recipe(_with(_path(BASE), 0.5))
    with pytest.raises(ValueError, match=r"sets lifecycle be_long_at_r: an exit the executor's orders do not follow"):
        Executor(None, None, on, None, lambda: 0)
    off = parse_recipe(_with(_path(BASE), None))
    assert Executor(None, None, off, None, lambda: 0).recipe is off           # the check is the first statement


# ---- the part: positions.step --------------------------------------------------------------------------------------

def _lc(be_long_at_r=0.5, be_at_r=None, move_sl_to_be=True, max_hold_h=36.0):
    return Lifecycle(expiry_h=24.0, max_hold_h=max_hold_h, tp1_close_pct=50.0, move_sl_to_be=move_sl_to_be,
                     max_pending=6, be_at_r=be_at_r, be_long_at_r=be_long_at_r)


def _long(tp2=110.0):
    return Position(1, 100.0, 98.0, 105.0, tp2, 0)          # risk 2


def _short(tp2=90.0):
    return Position(-1, 100.0, 102.0, 95.0, tp2, 0)         # risk 2


def _bar(pos, lc, k, high, low, close=None, rule="touch"):
    """Step bar ``k`` (k = 0: the fill bar), an hour after the previous one; True when the position closed."""
    close = (high + low) / 2 if close is None else close
    return step(pos, high, low, close, pos.open_t + k * HOUR_MS, k == 0, lc, rule)


@pytest.mark.parametrize("rule", RULES)
def test_case_1_the_fill_bar_never_arms(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 102.0, 99.0, rule=rule)               # +1R on the fill bar
    assert not pos.be_armed and pos.sl_now == 98.0 and pos.r is None


@pytest.mark.parametrize("rule", RULES)
def test_case_2_arms_at_exactly_the_threshold_and_exits_be_at_the_entry(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 102.0, 99.0, rule=rule)
    assert not _bar(pos, lc, 1, 101.0, 99.5, rule=rule)               # exactly +0.5R; the stop check ran on 98
    assert pos.be_armed and pos.sl_now == 100.0 and pos.r is None and not pos.tp1_hit
    assert _bar(pos, lc, 2, 100.5, 99.9, rule=rule)
    assert (pos.why, pos.r) == ("BE", 0.0) and legs(pos, lc) == [(1.0, "taker")]
    assert math.copysign(1.0, pos.r) == 1.0                           # +0.0, not -0.0


@pytest.mark.parametrize("rule", RULES)
def test_case_3_below_the_threshold_does_not_arm(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 102.0, 99.0, rule=rule)
    assert not _bar(pos, lc, 1, 100.99, 99.5, rule=rule)              # 0.495R
    assert not pos.be_armed and pos.sl_now == 98.0
    assert not _bar(pos, lc, 2, 100.5, 99.9, rule=rule)
    assert pos.r is None and not pos.be_armed and pos.sl_now == 98.0


@pytest.mark.parametrize("rule", RULES)
def test_case_4_same_bar_stop_first(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 102.0, 99.0, rule=rule)
    assert _bar(pos, lc, 1, 101.5, 97.9, rule=rule)                   # +0.75R and the original stop on one bar
    assert (pos.why, pos.r) == ("SL", -1.0) and not pos.be_armed and pos.sl_now == 98.0
    assert legs(pos, lc) == [(1.0, "taker")]


@pytest.mark.parametrize("rule", RULES)
def test_case_5_shorts_are_unchanged(rule):
    pos, lc = _short(), _lc()
    assert not _bar(pos, lc, 0, 100.5, 99.0, rule=rule)
    assert not _bar(pos, lc, 1, 100.5, 98.0, rule=rule)               # +1R in favour of the short
    assert not pos.be_armed and pos.sl_now == 102.0
    assert not _bar(pos, lc, 2, 100.5, 99.5, rule=rule)               # above the entry: no exit
    assert pos.r is None and not pos.be_armed
    assert _bar(pos, lc, 3, 102.0, 100.0, rule=rule)                  # the original stop: SL, not BE
    assert (pos.why, pos.r) == ("SL", -1.0)


@pytest.mark.parametrize("rule", RULES)
def test_a_short_that_be_at_r_would_arm_is_not_armed(rule):
    bars = [(100.5, 99.0), (100.5, 98.0), (100.5, 99.5), (102.0, 100.0)]

    def close_bar(pos, lc):
        return next((k for k, (h, l) in enumerate(bars) if _bar(pos, lc, k, h, l, rule=rule)), None)

    on, ctl = _short(), _short()
    assert close_bar(ctl, _lc(be_long_at_r=None, be_at_r=0.5)) == 2                 # control: be_at_r exits BE
    assert (ctl.why, ctl.r, ctl.be_armed) == ("BE", 0.0, True)
    assert close_bar(on, _lc()) == 3
    assert (on.why, on.r, on.be_armed) == ("SL", -1.0, False)


def test_case_6_after_tp1_a_half_r_bar_changes_nothing():
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 100.5, 99.0)
    assert not _bar(pos, lc, 1, 105.0, 100.2)                         # TP1 (+2.5R); the TP1 bar does not arm
    assert pos.tp1_hit and pos.sl_now == 100.0 and not pos.be_armed   # move_sl_to_be
    assert not _bar(pos, lc, 2, 101.0, 100.5)                         # +0.5R after TP1
    assert pos.tp1_hit and pos.sl_now == 100.0 and not pos.be_armed and pos.r is None


def test_case_6_after_tp1_without_move_sl_to_be_a_half_r_bar_does_not_arm():
    pos, lc = _long(), _lc(move_sl_to_be=False)
    assert not _bar(pos, lc, 0, 100.5, 99.0)
    assert not _bar(pos, lc, 1, 105.0, 99.0)                          # TP1
    assert pos.tp1_hit and pos.sl_now == 98.0 and not pos.be_armed
    assert not _bar(pos, lc, 2, 101.0, 99.0)                          # +0.5R after TP1
    assert pos.sl_now == 98.0 and not pos.be_armed and pos.r is None
    assert _bar(pos, lc, 3, 99.0, 97.5)
    assert (pos.why, pos.r) == ("SL", 0.5 * 2.5 + 0.5 * -1.0)


def test_case_7_armed_then_tp1_without_move_sl_to_be_keeps_the_entry_stop():
    pos, lc = _long(), _lc(move_sl_to_be=False)
    assert not _bar(pos, lc, 0, 100.5, 99.0)
    assert not _bar(pos, lc, 1, 101.0, 99.5)                          # armed
    assert pos.be_armed and pos.sl_now == 100.0
    assert not _bar(pos, lc, 2, 105.0, 100.5)                         # TP1
    assert pos.tp1_hit and pos.sl_now == 100.0
    assert _bar(pos, lc, 3, 101.0, 99.9)
    w1, r1 = 0.5, (105.0 - 100.0) / 2.0
    assert (pos.why, pos.r) == ("BE", w1 * r1) and legs(pos, lc) == [(0.5, "maker"), (0.5, "taker")]


def test_armed_stays_armed_and_the_stop_never_moves_back():
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 100.5, 99.0)
    assert not _bar(pos, lc, 1, 102.0, 99.5)                          # +1R
    for k in range(2, 6):
        assert not _bar(pos, lc, k, 100.8, 100.1)
        assert pos.be_armed and pos.sl_now == 100.0


def test_single_target_and_tp2_after_arming():
    pos, lc = _long(tp2=math.nan), _lc()
    for k, (h, l) in enumerate([(100.5, 99.0), (101.0, 99.5)]):
        assert not _bar(pos, lc, k, h, l)
    assert pos.be_armed and _bar(pos, lc, 2, 105.0, 100.5)
    assert (pos.why, pos.r) == ("TP1", 2.5) and legs(pos, lc) == [(1.0, "maker")]
    pos = _long()
    for k, (h, l) in enumerate([(100.5, 99.0), (101.0, 99.5), (105.0, 100.5)]):
        assert not _bar(pos, lc, k, h, l)
    assert _bar(pos, lc, 3, 110.0, 104.0)
    assert (pos.why, pos.r) == ("TP2", 0.5 * 2.5 + 0.5 * 5.0) and legs(pos, lc) == [(0.5, "maker"), (0.5, "maker")]


def test_max_hold_bar_closes_before_arming():
    pos, lc = _long(), _lc(max_hold_h=1.0)
    assert not _bar(pos, lc, 0, 100.5, 99.0)
    assert _bar(pos, lc, 1, 101.0, 99.5, close=100.5)
    assert (pos.why, pos.r) == ("MAX_HOLD", 0.25) and not pos.be_armed


def test_off_never_arms():
    for lc in (_lc(be_long_at_r=None), _lc(be_long_at_r=None, move_sl_to_be=False)):
        pos = Position(1, 100.0, 98.0, 130.0, 140.0, 0)
        assert not _bar(pos, lc, 0, 100.5, 99.0)
        assert not _bar(pos, lc, 1, 110.0, 99.0)                      # +5R
        assert not pos.be_armed and pos.sl_now == 98.0
        assert _bar(pos, lc, 2, 101.0, 98.0)
        assert (pos.why, pos.r) == ("SL", -1.0)


# ---- equivalence: be_long_at_r = be_at_r on longs, = off on shorts -------------------------------------------------

def _random_case(rng, d):
    """One position of direction ``d`` and up to 60 random bars (high, low, close) around its entry."""
    risk = rng.uniform(0.5, 3.0)
    entry = 100.0
    tp1 = entry + d * risk * rng.uniform(0.8, 3.0)
    tp2 = math.nan if rng.random() < 0.3 else tp1 + d * risk * rng.uniform(0.5, 3.0)
    pos = Position(d, entry, entry - d * risk, tp1, tp2, 0)
    px, bars = entry, []
    for _ in range(60):
        o = px
        px = px + rng.gauss(0.0, risk * 0.4)
        bars.append((max(o, px) + abs(rng.gauss(0.0, risk * 0.3)), min(o, px) - abs(rng.gauss(0.0, risk * 0.3)), px))
    return pos, bars


def _trace(pos, bars, lc, rule):
    out = []
    for k, (h, l, c) in enumerate(bars):
        closed = step(pos, h, l, c, pos.open_t + k * HOUR_MS, k == 0, lc, rule)
        out.append((closed, None if pos.r is None else pos.r.hex(), pos.why, pos.sl_now.hex(), pos.be_armed,
                    pos.tp1_hit))
        if closed:
            break
    return out


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("x", [0.3, 0.5, 1.0])
def test_on_longs_be_long_at_r_is_bit_identical_to_be_at_r(x, rule):
    rng, seen = random.Random(7), Counter()
    for _ in range(400):
        pos, bars = _random_case(rng, 1)
        for move, hold in ((True, 36.0), (False, 36.0), (True, 6.0)):
            a, b = copy.deepcopy(pos), copy.deepcopy(pos)
            ta = _trace(a, bars, _lc(be_long_at_r=x, move_sl_to_be=move, max_hold_h=hold), rule)
            tb = _trace(b, bars, _lc(be_long_at_r=None, be_at_r=x, move_sl_to_be=move, max_hold_h=hold), rule)
            assert ta == tb
            seen[a.why] += 1
            seen["armed"] += a.be_armed
    assert seen["BE"] > 0 and seen["armed"] > 0 and seen["SL"] > 0, seen


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("x", [0.3, 0.5, 1.0])
def test_on_shorts_be_long_at_r_is_bit_identical_to_off(x, rule):
    rng, seen = random.Random(11), Counter()
    for _ in range(400):
        pos, bars = _random_case(rng, -1)
        for move, hold in ((True, 36.0), (False, 36.0), (True, 6.0)):
            a, b, c = copy.deepcopy(pos), copy.deepcopy(pos), copy.deepcopy(pos)
            ta = _trace(a, bars, _lc(be_long_at_r=x, move_sl_to_be=move, max_hold_h=hold), rule)
            tb = _trace(b, bars, _lc(be_long_at_r=None, move_sl_to_be=move, max_hold_h=hold), rule)
            assert ta == tb and not a.be_armed
            tc = _trace(c, bars, _lc(be_long_at_r=None, be_at_r=x, move_sl_to_be=move, max_hold_h=hold), rule)
            seen["be_at_r_differs"] += ta != tc                         # control: be_at_r does act on shorts
    assert seen["be_at_r_differs"] > 0, seen


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def _pre_tp1_be(t):
    return t.why == "BE" and t.legs == [(1.0, "taker")]


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(_path(BASE), 0.5))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, "15m", "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf="15m"), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", sorted(PORTED))
def test_null_be_long_at_r_runs_as_the_recipe_without_the_key(name, symbol):
    base, off = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events


# (recipe, entry TF) with the key 0.5: the request recipe (from its base) at 15m (shorts only on the fixtures), the
# short-only sweep_1h at 15m and the two with longs on the fixtures at 5m (pin_fvg_ce, be_at_r's base
# e1-i2-comparator-1)
ENGINE = [(BASE, "15m"), ("sweep_1h", "15m"), ("pin_fvg_ce", "5m"), ("gen/e1-i2-comparator-1", "5m")]
WITH_LONGS = ("pin_fvg_ce", "gen/e1-i2-comparator-1")


def _ident(t):
    return t.open_t, t.dir, t.entry, t.sl


@pytest.mark.parametrize("name, tf", ENGINE)
def test_engine_longs_follow_be_at_r_and_shorts_follow_off(name, tf):
    """With the key 0.5: arming is unchanged (not a veto, no funnel key, no event kind); every pre-TP1 BE exit is a
    long at r 0.0; a long that the be_at_r 0.5 run also opened (same open_t / dir / entry / sl) closes exactly as there,
    a short that the off run also opened closes exactly as there; with no long in the off run the whole run is the off
    run."""
    on = parse_recipe(_with(_path(name), 0.5))
    be = parse_recipe(_with(_path(name), None, be_at_r=0.5))
    off = load_recipe(_path(name))
    cfg = RunConfig(entry_tf=tf)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(on, tf, symbol)
        a, b, c = (run_symbol(r, cfg, data, symbol) for r in (on, be, off))
        assert a.funnel["SEEN"] == c.funnel["SEEN"] and a.funnel["ARMED"] == c.funnel["ARMED"], symbol
        assert set(a.funnel) <= set(c.funnel) | {"SKIPPED"}, symbol
        assert {e["kind"] for e in a.events} <= {"ARMED", "FILLED", "TP1", "CLOSED", "CANCELLED"}, symbol
        ref = {1: {_ident(t): _key(t) for t in b.trades if t.dir == 1},
               -1: {_ident(t): _key(t) for t in c.trades if t.dir == -1}}
        for t in a.trades:
            if _pre_tp1_be(t):
                assert t.dir == 1 and t.r == 0.0 and t.mfe_r >= 0.5 and t.bars_held >= 2, (symbol, t)
                seen["long_be"] += 1
            if _ident(t) in ref[t.dir]:
                assert _key(t) == ref[t.dir][_ident(t)], (symbol, t)
                seen["same_long" if t.dir == 1 else "same_short"] += 1
        assert not any(_pre_tp1_be(t) for t in c.trades), symbol                  # off: BE only after TP1
        if not any(t.dir == 1 for t in c.trades):
            assert [_key(t) for t in a.trades] == [_key(t) for t in c.trades] and a.events == c.events, symbol
            assert a.funnel == c.funnel, symbol
        seen["trades"] += len(a.trades)
        seen["longs"] += sum(t.dir == 1 for t in a.trades)
        seen["shorts"] += sum(t.dir == -1 for t in a.trades)
        seen["short_be_under_be_at_r"] += sum(_pre_tp1_be(t) and t.dir == -1 for t in b.trades)
    assert seen["trades"] > 0, seen
    assert seen["same_long"] > 0 or not seen["longs"], seen
    assert seen["same_short"] > 0 or not seen["shorts"], seen
    if name in WITH_LONGS:
        assert seen["long_be"] > 0 and seen["same_long"] > 0 and seen["same_short"] > 0, seen
    if name == "sweep_1h":                              # be_at_r acts on its shorts, be_long_at_r does not
        assert seen["longs"] == 0 and seen["short_be_under_be_at_r"] > 0, seen


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                                       # per (recipe, entry TF) and fixture


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _replay(monkeypatch, rec, cfg, data, symbol):
    """Trades and the arming log [(open time of the arming bar, position open_t, dir)] of one run."""
    log = []
    with monkeypatch.context() as m:
        real = core.step

        def spy(pos, high, low, close, t, fill_bar, lc, rule):
            was = pos.be_armed
            out = real(pos, high, low, close, t, fill_bar, lc, rule)
            if pos.be_armed and not was:
                log.append((int(t), int(pos.open_t), int(pos.dir)))
            return out

        m.setattr(core, "step", spy)
        res = run_symbol(rec, cfg, data, symbol)
    return res.trades, log


def _cut_bars(decided, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``decided``, the rest an even grid from 10 %."""
    picks = {decided[j] for j in np.linspace(0, len(decided) - 1, min(CUTS // 2, len(decided))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


LOOKAHEAD = ENGINE


@pytest.mark.parametrize("name, tf", LOOKAHEAD)
def test_be_long_exits_do_not_depend_on_later_bars(monkeypatch, name, tf):
    """Cuts on arming bars, BE exit bars, the bar before each and a grid: every trade closed by the cut and every
    arming up to it are unchanged, none closes after it, and only longs arm."""
    rec, cfg = parse_recipe(_with(_path(name), 0.5)), RunConfig(entry_tf=tf)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        trades, log = _replay(monkeypatch, rec, cfg, data, symbol)
        assert all(d == 1 for _, _, d in log), symbol
        arms = [int(np.searchsorted(t, a[0])) for a in log]
        exits = [int(np.searchsorted(t, x.close_t)) for x in trades if _pre_tp1_be(x)]
        decided = {*arms, *(k - 1 for k in arms), *exits, *(k - 1 for k in exits)}
        cuts = _cut_bars(sorted(k for k in decided if 0 <= k <= len(t) - 2), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            tk = int(t[k])
            part, part_log = _replay(monkeypatch, rec, cfg, _truncate(data, tk + TF_MS[tf]), symbol)
            assert [_key(x) for x in part if x.close_t <= tk] == [_key(x) for x in trades if x.close_t <= tk], \
                (symbol, k)
            assert all(x.close_t <= tk for x in part), (symbol, k)
            assert part_log == [a for a in log if a[0] <= tk], (symbol, k)
            seen["armed_on_cut"] += sum(a[0] == tk for a in part_log)
            seen["be_on_cut"] += sum(_pre_tp1_be(x) and x.close_t == tk for x in part)
            seen["be_before_cut"] += sum(_pre_tp1_be(x) for x in part)
    if name in WITH_LONGS:
        assert seen["armed_on_cut"] > 0 and seen["be_on_cut"] > 0 and seen["be_before_cut"] > 0, seen
