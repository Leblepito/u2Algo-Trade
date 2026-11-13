"""Part ``entry.leg_discount`` (H-e3-i2-3m-2, c2-fvg-ob; the same part as the duplicate H-e3-i2-15m-1): the resting
limit must sit in the discount (long) / premium (short) part of the last impulse leg.

Schema: ``entry.leg_discount {lo, hi}`` — a block, both keys required and no other key; numbers with 0 <= lo < hi <= 1
(bool rejected). Absent or null = off and left out of ``recipe_hash`` (every existing hash is unchanged). Only for the
zones with a leg: break_window_ob_bb, choch_ob, pre_choch_fvg (box_edge / level_reclaim are rejected).

Rule (``u2algo.parts.entry``): the limit z.px is fixed at arming on entry bar i (close[i] read, so bar i is closed).
retr = (leg_high - z.px) / (leg_high - leg_low) for a long, (z.px - leg_low) / (leg_high - leg_low) for a short; the
setup arms only when lo <= retr <= hi (inclusive), else funnel ``NOT_DISCOUNT``, fail-closed for a NaN leg end,
leg_high <= leg_low or a missing swing. The leg:
(A) structure 'choch' (zones choch_ob / pre_choch_fvg): long leg_low = Setup.ext, leg_high = max(ch.h[s_i .. i]) with
    s_i = the first entry bar opening at/after Setup.anchor_t (as ``entry._pick_fvg``) and i the arming (CHoCH) bar;
    short leg_high = Setup.ext, leg_low = min(ch.l[s_i .. i]).
(B) zone break_window_ob_bb (htf_wick / bos_displacement, structure none): on the trigger.tf frame k = the bar opening
    at Setup.window[0] (the break bar); long leg_low = l[j - swing_len] of the latest j <= k with legacy
    leg_changes(high, low, swing_len)[j] == +1 (the htf_wicks swing-low state at the break bar), leg_high = max high of
    the trigger.tf bars k .. m, m = the last one closed by bar i's close (open + tf <= t[i] + entry TF); short
    leg_high = h[j - swing_len] of the latest -1, leg_low = min low k .. m.
Arming order: ... -> RR_GT_MAX -> NOT_DISCOUNT -> VOL_REGIME -> Kronos -> ARMED."""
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
from u2algo.legacy.ict_sweep_eval import Cand, leg_changes
from u2algo.parts import entry as entry_part
from u2algo.parts.entry import NOT_DISCOUNT, HtfLegs, Zone, htf_legs, impulse_leg, not_discount, retracement
from u2algo.parts.trigger import Setup
from u2algo.recipe import (LEG_ZONES, ZONES, Entry, LegDiscount, diff_recipes, load_recipe, parse_recipe,
                           recipe_hash)
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
BLOCK = {"lo": 0.5, "hi": 0.79}
BAND = LegDiscount(lo=0.5, hi=0.79)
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
    "gen/e3-i1-s3-regime-1": "ffc0b61774d8", "gen/e3-i1-s3-regime-2": "11eeb587115b", "pin_fvg_ce": "afa1e4be0f4b",
    "pin_fvg_touch": "4576b9ac17f4", "sweep_1h": "3232a3fd1675", "wick_4h": "2f7ff8bf04e4"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}
# the request's two challengers = their bases + entry.leg_discount {lo 0.5, hi 0.79}
BASES = {"e3-i2-c2-fvg-ob-1": "gen/e1-i6-s3-regime-2", "e3-i2-c2-fvg-ob-2": "gen/e2-i10-comparator-1"}
BASE_HASHES = {"gen/e1-i6-s3-regime-2": "de3f5dd33897", "gen/e2-i10-comparator-1": "55bd71f21a02"}
T0 = 1704067200000                                      # 2024-01-01 00:00 UTC
M15, H4 = TF_MS["15m"], TF_MS["4h"]


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    raw["entry"]["leg_discount"] = copy.deepcopy(value)
    return raw


def _req(name, **entry):
    """The request recipe ``name`` built as its base + the block (+ ``entry`` overrides)."""
    raw = _with(_path(BASES[name]), BLOCK)
    raw["entry"].update(entry)
    raw["name"] = name
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    r = load_recipe(_path(name))
    assert r.entry.leg_discount is None
    assert recipe_hash(r) == recipe_hash(parse_recipe(_with(_path(name), None))) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.entry.leg_discount is None and null.entry.leg_discount is None
    assert recipe_hash(absent) == recipe_hash(null) == PORTED[name]
    assert diff_recipes(absent, null) == [] and absent.entry == null.entry


@pytest.mark.parametrize("name", sorted(BASE_HASHES))
def test_the_request_bases_keep_their_hash(name):
    assert recipe_hash(load_recipe(_path(name))) == recipe_hash(parse_recipe(_with(_path(name), None))) == \
        BASE_HASHES[name]


@pytest.mark.parametrize("path", sorted((ROOT / "recipes").glob("*.yaml")) + sorted(GEN.glob("*.yaml")),
                         ids=lambda p: p.stem)
def test_every_recipe_on_disk_hashes_as_with_a_null_key(path):
    """Also the uncommitted ones of this iteration; a file that does not load (it waits for another part) or that sets
    the key (it changes the logic) is skipped."""
    raw = _raw(path)
    if (raw.get("entry") or {}).get("leg_discount") is not None:
        pytest.skip(f"{path.name} sets entry.leg_discount")
    try:
        r = load_recipe(path)
    except ValueError as e:
        pytest.skip(f"{path.name} does not load here: {e}")
    assert recipe_hash(parse_recipe(_with(path, None))) == recipe_hash(r)


@pytest.mark.parametrize("name", ["pin_fvg_touch", "sweep_1h", "wick_4h"])
def test_leg_discount_loads_from_the_entry_block(name):
    r = parse_recipe(_with(_path(name), BLOCK))
    assert r.entry.leg_discount == BAND and isinstance(r.entry.leg_discount.lo, float)
    ints = parse_recipe(_with(_path(name), {"lo": 0, "hi": 1})).entry.leg_discount
    assert (ints.lo, ints.hi) == (0.0, 1.0) and isinstance(ints.lo, float) and isinstance(ints.hi, float)


def test_leg_discount_is_keyword_only_and_fvg_body_min_stays_the_last_entry_field():
    assert Entry(zone="pre_choch_fvg", price="touch").leg_discount is None
    e = Entry("pre_choch_fvg", "ce", 0.6)                           # the earlier keys keep their positional order
    assert (e.fvg_body_min, e.leg_discount) == (0.6, None)
    assert Entry("choch_ob", "touch", leg_discount=BAND).leg_discount == BAND
    names = [f.name for f in dataclasses.fields(Entry)]
    assert names[-1] == "fvg_body_min" and "leg_discount" in names
    assert [f.name for f in dataclasses.fields(LegDiscount)] == ["lo", "hi"]


def test_the_leg_zones():
    assert LEG_ZONES == ("break_window_ob_bb", "choch_ob", "pre_choch_fvg") and set(LEG_ZONES) <= set(ZONES)


@pytest.mark.parametrize("name", ["pin_fvg_touch", "sweep_1h", "wick_4h", *sorted(BASE_HASHES)])
def test_set_leg_discount_is_one_diff_entry_and_logic_for_the_hash(name):
    base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), BLOCK))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("entry.leg_discount", None, BLOCK)]
    assert diff_recipes(r, base) == [("entry.leg_discount", BLOCK, None)]
    assert recipe_hash(parse_recipe(_with(_path(name), dict(BLOCK)))) == recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(_path(name), {"lo": 0.5, "hi": 0.79}))) == recipe_hash(r)
    hashes = {recipe_hash(r), recipe_hash(base)}
    for v in ({"lo": 0.5, "hi": 0.8}, {"lo": 0.382, "hi": 0.79}, {"lo": 0, "hi": 1}):
        hashes.add(recipe_hash(parse_recipe(_with(_path(name), v))))
    assert len(hashes) == 5
    other = parse_recipe(_with(_path(name), {"lo": 0.5, "hi": 0.8}))
    assert diff_recipes(r, other) == [("entry.leg_discount.hi", 0.79, 0.8)]


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "sweep_1h.yaml"
    p.write_text(yaml.safe_dump(_with(_path("sweep_1h"), BLOCK), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("sweep_1h")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ['entry.leg_discount: null -> {"lo": 0.5, "hi": 0.79}']


@pytest.mark.parametrize("value, msg", [
    ({"lo": 0.79, "hi": 0.5}, r"entry\.leg_discount: lo must be < hi, got lo 0\.79, hi 0\.5"),
    ({"lo": 0.5, "hi": 0.5}, r"entry\.leg_discount: lo must be < hi"),
    ({"lo": -0.1, "hi": 0.79}, r"entry\.leg_discount\.lo: must be >= 0, got -0\.1"),
    ({"lo": 0.5, "hi": 1.2}, r"entry\.leg_discount\.hi: must be <= 1, got 1\.2"),
    ({"lo": float("nan"), "hi": 0.79}, r"entry\.leg_discount\.lo: must be >= 0"),
    ({"lo": 0.5, "hi": float("nan")}, r"entry\.leg_discount\.hi: must be <= 1"),
    ({"lo": 0.5, "hi": float("inf")}, r"entry\.leg_discount\.hi: must be <= 1"),
    ({"lo": 0.5, "hi": 0.79, "mid": 0.6}, r"entry\.leg_discount\.mid: unknown key"),
    ({"lo": 0.5}, r"entry\.leg_discount\.hi: missing key"),
    ({"hi": 0.79}, r"entry\.leg_discount\.lo: missing key"),
    ({}, r"entry\.leg_discount\.hi: missing key"),
    ({"lo": True, "hi": 0.79}, r"entry\.leg_discount\.lo: expected a number, got True"),
    ({"lo": 0, "hi": False}, r"entry\.leg_discount\.hi: expected a number, got False"),
    ({"lo": "0.5", "hi": 0.79}, r"entry\.leg_discount\.lo: expected a number"),
    ({"lo": 0.5, "hi": None}, r"entry\.leg_discount\.hi: expected a number"),
    ([0.5, 0.79], r"entry\.leg_discount: expected a mapping"),
    (0.5, r"entry\.leg_discount: expected a mapping"),
    (True, r"entry\.leg_discount: expected a mapping"),
])
def test_invalid_leg_discount_rejected(value, msg):
    with pytest.raises(ValueError, match=msg):
        parse_recipe(_with(_path("pin_fvg_touch"), value))


@pytest.mark.parametrize("value", [{"lo": 0, "hi": 1}, {"lo": 0.0, "hi": 1e-9}, {"lo": 0.999, "hi": 1.0}, BLOCK,
                                   {"lo": 0.382, "hi": 0.618}])
def test_valid_leg_discount_accepted(value):
    g = parse_recipe(_with(_path("pin_fvg_touch"), value)).entry.leg_discount
    assert dataclasses.asdict(g) == {k: float(v) for k, v in value.items()}


@pytest.mark.parametrize("name, zone", [("gen/e3-i1-s3-regime-1", "box_edge"),
                                        ("gen/e3-i1-c1-patterns-1", "level_reclaim")])
def test_zones_without_a_leg_reject_the_key(name, zone):
    assert load_recipe(_path(name)).entry.zone == zone
    msg = (r"entry\.leg_discount: needs entry\.zone in \['break_window_ob_bb', 'choch_ob', 'pre_choch_fvg'\] "
           rf"\(a zone with an impulse leg\), got '{zone}'")
    with pytest.raises(ValueError, match=msg):
        parse_recipe(_with(_path(name), BLOCK))
    assert parse_recipe(_with(_path(name), None)).entry.leg_discount is None       # null is allowed with any zone


def test_invalid_leg_discount_is_listed_with_the_other_errors():
    raw = _with(_path("pin_fvg_touch"), {"lo": True, "hi": 0.79, "x": 1})
    raw["entry"]["price"] = "half"
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    msg = str(e.value)
    for want in ("entry.leg_discount.lo: expected a number", "entry.leg_discount.x: unknown key", "entry.price"):
        assert want in msg, want
    raw = _with(_path("pin_fvg_touch"), {"lo": -1, "hi": 2})
    raw["lifecycle"]["expiry_h"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    msg = str(e.value)
    for want in ("entry.leg_discount.lo: must be >= 0", "entry.leg_discount.hi: must be <= 1", "lifecycle.expiry_h"):
        assert want in msg, want


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_leg_discount(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    base, r = load_recipe(_path(BASES[name])), load_recipe(path)
    assert recipe_hash(base) == BASE_HASHES[BASES[name]]
    assert diff_recipes(base, r) == [("entry.leg_discount", None, BLOCK), ("name", base.name, name)]
    assert r == parse_recipe(_req(name)) and recipe_hash(r) == recipe_hash(parse_recipe(_req(name)))
    assert r.meta == {"hypothesis": "H-e3-i2-3m-2", "base": base.name, "agent": "c2-fvg-ob"}
    capsys.readouterr()
    assert main(["diff", str(_path(BASES[name])), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        'entry.leg_discount: null -> {"lo": 0.5, "hi": 0.79}', f'name: "{base.name}" -> "{name}"']


# ---- the rule ------------------------------------------------------------------------------------------------------

def test_off_never_vetoes():
    for leg in ((100.0, 110.0), (math.nan, math.nan), (110.0, 100.0)):
        for px in (104.0, 107.0, math.nan):
            assert not_discount(None, 1, px, *leg) is None and not_discount(None, -1, px, *leg) is None


@pytest.mark.parametrize("px, retr, want", [(104.0, 0.6, None), (107.0, 0.3, NOT_DISCOUNT), (101.0, 0.9, NOT_DISCOUNT)])
def test_long_leg_100_to_110(px, retr, want):
    """H-e3-i2-15m-1 case: leg_low 100, leg_high 110, band [0.5, 0.79]."""
    assert retracement(1, px, 100.0, 110.0) == pytest.approx(retr)
    assert not_discount(BAND, 1, px, 100.0, 110.0) == want


@pytest.mark.parametrize("px, retr, want", [(106.0, 0.6, None), (103.0, 0.3, NOT_DISCOUNT), (109.0, 0.9, NOT_DISCOUNT)])
def test_short_mirror(px, retr, want):
    assert retracement(-1, px, 100.0, 110.0) == pytest.approx(retr)
    assert not_discount(BAND, -1, px, 100.0, 110.0) == want


def test_bounds_are_inclusive():
    band = LegDiscount(lo=0.5, hi=0.75)
    assert retracement(1, 104.0, 100.0, 108.0) == 0.5 and not_discount(band, 1, 104.0, 100.0, 108.0) is None
    assert retracement(1, 102.0, 100.0, 108.0) == 0.75 and not_discount(band, 1, 102.0, 100.0, 108.0) is None
    assert not_discount(band, 1, 104.01, 100.0, 108.0) == NOT_DISCOUNT          # just below 0.5
    assert not_discount(band, 1, 101.99, 100.0, 108.0) == NOT_DISCOUNT          # just above 0.75
    assert not_discount(band, -1, 104.0, 100.0, 108.0) is None                  # short: (104 - 100) / 8 = 0.5
    assert not_discount(band, -1, 106.0, 100.0, 108.0) is None                  # 0.75


@pytest.mark.parametrize("leg", [(100.0, 100.0), (110.0, 100.0), (math.nan, 110.0), (100.0, math.nan),
                                 (math.nan, math.nan)])
@pytest.mark.parametrize("d", [1, -1])
def test_a_degenerate_leg_fails_closed(leg, d):
    wide = LegDiscount(lo=0.0, hi=1.0)
    assert math.isnan(retracement(d, 100.0, *leg))
    for px in (95.0, 100.0, 104.0, 105.0, 110.0):
        assert not_discount(wide, d, px, *leg) == NOT_DISCOUNT


def test_a_limit_outside_the_leg_is_outside_every_band():
    wide = LegDiscount(lo=0.0, hi=1.0)
    assert retracement(1, 99.0, 100.0, 110.0) == pytest.approx(1.1) and not_discount(wide, 1, 99.0, 100.0, 110.0)
    assert retracement(1, 111.0, 100.0, 110.0) == pytest.approx(-0.1) and not_discount(wide, 1, 111.0, 100.0, 110.0)
    assert not_discount(wide, 1, 100.0, 100.0, 110.0) is None and not_discount(wide, 1, 110.0, 100.0, 110.0) is None


# ---- leg (A): structure choch, the entry bars from the anchor through the CHoCH bar ---------------------------------

def _chart(h, l, c_i=None, i=5):
    t = T0 + M15 * np.arange(len(h), dtype=np.int64)
    c = (np.asarray(h, dtype=float) + np.asarray(l, dtype=float)) / 2
    if c_i is not None:
        c[i] = c_i
    return SimpleNamespace(t=t, h=np.asarray(h, dtype=float), l=np.asarray(l, dtype=float), c=c,
                           o=c.copy(), atr14=np.ones(len(h)))


# bar 1 (high 130 / low 80) opens before the anchor, bar 6 (high 120 / low 90) after the CHoCH bar i = 5
LONG_H = [101.0, 130.0, 105.0, 110.0, 108.0, 109.0, 120.0, 101.0]
LONG_L = [99.0, 80.0, 103.0, 104.0, 104.0, 105.0, 90.0, 99.0]
SHORT_H = [101.0, 130.0, 109.0, 108.0, 107.0, 106.0, 120.0, 101.0]
SHORT_L = [99.0, 80.0, 105.0, 100.0, 102.0, 101.5, 90.0, 99.0]
ANCHOR = T0 + M15 + 5 * 60_000                         # inside bar 1: the first bar opening at/after it is bar 2
PIN = Entry("pre_choch_fvg", "touch", leg_discount=BAND)


def _pin_setup(d=1, anchor=ANCHOR):
    return Setup(d, T0, 100.0 if d == 1 else 110.0, anchor, 0, 0, 0)


def test_choch_leg_reads_the_entry_bars_from_the_anchor_through_the_choch_bar():
    ch = _chart(LONG_H, LONG_L)
    t_close = int(ch.t[5]) + M15
    assert impulse_leg(PIN, ch, 5, _pin_setup(1), None, t_close) == (100.0, 110.0)
    assert impulse_leg(PIN, ch, 4, _pin_setup(1), None, t_close) == (100.0, 110.0)
    assert impulse_leg(PIN, ch, 2, _pin_setup(1), None, t_close) == (100.0, 105.0)
    assert impulse_leg(PIN, ch, 6, _pin_setup(1), None, t_close) == (100.0, 120.0)    # bar 6 only once it is i
    ch = _chart(SHORT_H, SHORT_L)
    assert impulse_leg(PIN, ch, 5, _pin_setup(-1), None, t_close) == (100.0, 110.0)
    assert impulse_leg(PIN, ch, 6, _pin_setup(-1), None, t_close) == (90.0, 110.0)


def test_the_anchor_bar_is_the_first_opening_at_or_after_anchor_t():
    ch = _chart(LONG_H, LONG_L)
    t_close = int(ch.t[5]) + M15
    assert impulse_leg(PIN, ch, 5, _pin_setup(1, int(ch.t[2])), None, t_close) == (100.0, 110.0)
    assert impulse_leg(PIN, ch, 5, _pin_setup(1, int(ch.t[1])), None, t_close) == (100.0, 130.0)
    assert impulse_leg(PIN, ch, 5, _pin_setup(1, int(ch.t[1]) + 1), None, t_close) == (100.0, 110.0)
    assert impulse_leg(PIN, ch, 5, _pin_setup(1, int(ch.t[0]) - H4), None, t_close) == (100.0, 130.0)


@pytest.mark.parametrize("d", [1, -1])
def test_choch_leg_fails_closed_without_bars_or_on_a_nan(d):
    ch = _chart(LONG_H, LONG_L)
    t_close = int(ch.t[5]) + M15
    lo, hi = impulse_leg(PIN, ch, 1, _pin_setup(d), None, t_close)       # anchor after bar i: no bar
    assert math.isnan(lo) and math.isnan(hi)
    assert not_discount(BAND, d, 104.0, lo, hi) == NOT_DISCOUNT
    h, l = list(LONG_H), list(LONG_L)
    h[3], l[3] = math.nan, math.nan
    lo, hi = impulse_leg(PIN, _chart(h, l), 5, _pin_setup(d), None, t_close)
    assert math.isnan(hi if d == 1 else lo)
    assert not_discount(LegDiscount(0.0, 1.0), d, 104.0, lo, hi) == NOT_DISCOUNT


# ---- leg (B): zone break_window_ob_bb, the trigger.tf leg from the swing at the break bar ----------------------------

def _frame(highs, lows, t0=T0, ms=H4):
    h, l = np.asarray(highs, dtype=float), np.asarray(lows, dtype=float)
    mid = (h + l) / 2
    idx = pd.Index(t0 + ms * np.arange(len(h), dtype=np.int64), name="t")
    return pd.DataFrame({"open": mid, "high": h, "low": l, "close": mid, "volume": 1.0}, index=idx)


# H-e3-i2-15m-1 / the request: swing_len 2, the pivot low l[1] = 100 confirmed at bar 3, break bar 4, wick candle 5
LONG_FRAME = _frame([106, 104, 105, 106, 110, 108, 115], [102, 100, 101, 102, 103, 104, 105])
# mirror: pivot low at 1 (+1 at 3) so the pivot high h[4] = 110 flips the leg (-1 at 6); break bar 7, wick candle 8
SHORT_FRAME = _frame([104, 103, 106, 108, 110, 107, 106, 105, 102, 98],
                     [101, 99, 102, 104, 105, 104, 103, 100, 101, 95])
WICK = Entry("break_window_ob_bb", "ce", leg_discount=BAND)


def _tt(df):
    return df.index.to_numpy(dtype=np.int64)


def _break_setup(df, k, d=1, wick=None):
    tt = _tt(df)
    wick = k + 1 if wick is None else wick
    return Setup(d, int(tt[k]), 104.0, int(tt[wick]), 0, 0, 0, window=(int(tt[k]), int(tt[k]) + H4))


def _close_of_entry_bar_opening_at(df, j):
    """The close of the 15m entry bar opening at trigger.tf bar j's open."""
    return int(_tt(df)[j]) + M15


def test_leg_changes_of_the_frames():
    for df, want in ((LONG_FRAME, [0, 0, 0, 1, 0, 0, 0]), (SHORT_FRAME, [0, 0, 0, 1, 0, 0, -1, 0, 0, 0])):
        assert leg_changes(df["high"].to_numpy(float), df["low"].to_numpy(float), 2).tolist() == want


def test_htf_legs_is_the_swing_state_per_bar():
    legs = htf_legs(LONG_FRAME, 2, H4)
    assert isinstance(legs, HtfLegs)
    np.testing.assert_array_equal(legs.t, _tt(LONG_FRAME))
    np.testing.assert_array_equal(legs.close, _tt(LONG_FRAME) + H4)
    np.testing.assert_array_equal(legs.swing_lo, [np.nan, np.nan, np.nan, 100, 100, 100, 100])
    assert np.isnan(legs.swing_hi).all()
    legs = htf_legs(SHORT_FRAME, 2, H4)
    np.testing.assert_array_equal(legs.swing_lo, [np.nan] * 3 + [99.0] * 7)
    np.testing.assert_array_equal(legs.swing_hi, [np.nan] * 6 + [110.0] * 4)
    empty = htf_legs(LONG_FRAME.iloc[:0], 2, H4)
    assert len(empty.t) == len(empty.swing_lo) == len(empty.swing_hi) == 0


def test_break_leg_long_from_the_swing_low_through_the_last_closed_bar():
    """k = 4, the arming entry bar opens at bar 5's close: m = 5, bar 6 (high 115) is still open."""
    legs = htf_legs(LONG_FRAME, 2, H4)
    s = _break_setup(LONG_FRAME, 4)
    t_close = _close_of_entry_bar_opening_at(LONG_FRAME, 6)
    assert impulse_leg(WICK, None, 0, s, legs, t_close) == (100.0, 110.0)
    assert not_discount(BAND, 1, 104.0, 100.0, 110.0) is None
    assert not_discount(BAND, 1, 107.0, 100.0, 110.0) == NOT_DISCOUNT
    last = int(_tt(LONG_FRAME)[6]) + H4                 # the entry bar closing with bar 6: m = 6
    assert impulse_leg(WICK, None, 0, s, legs, last) == (100.0, 115.0)
    assert impulse_leg(WICK, None, 0, s, legs, last - 1) == (100.0, 110.0)
    assert impulse_leg(WICK, None, 0, s, legs, int(_tt(LONG_FRAME)[5])) == (100.0, 110.0)    # m = k = 4


def test_break_leg_short_mirror():
    legs = htf_legs(SHORT_FRAME, 2, H4)
    s = _break_setup(SHORT_FRAME, 7, d=-1)
    t_close = _close_of_entry_bar_opening_at(SHORT_FRAME, 9)
    assert impulse_leg(WICK, None, 0, s, legs, t_close) == (100.0, 110.0)
    assert not_discount(BAND, -1, 106.0, 100.0, 110.0) is None
    assert not_discount(BAND, -1, 103.0, 100.0, 110.0) == NOT_DISCOUNT
    assert impulse_leg(WICK, None, 0, s, legs, int(_tt(SHORT_FRAME)[9]) + H4) == (95.0, 110.0)   # bar 9 closed


def test_break_leg_without_a_confirmed_swing_fails_closed():
    """Break bar k = 2: no leg_changes +1 on a bar <= 2 (the +1 at bar 3 comes after the break and is not read)."""
    legs = htf_legs(LONG_FRAME, 2, H4)
    lo, hi = impulse_leg(WICK, None, 0, _break_setup(LONG_FRAME, 2), legs,
                         _close_of_entry_bar_opening_at(LONG_FRAME, 6))
    assert math.isnan(lo) and hi == 110.0
    assert not_discount(LegDiscount(0.0, 1.0), 1, 104.0, lo, hi) == NOT_DISCOUNT
    lo, hi = impulse_leg(WICK, None, 0, _break_setup(LONG_FRAME, 4, d=-1), legs,     # no -1 at all: no swing high
                         _close_of_entry_bar_opening_at(LONG_FRAME, 6))
    assert math.isnan(hi) and lo == 103.0
    assert not_discount(LegDiscount(0.0, 1.0), -1, 104.0, lo, hi) == NOT_DISCOUNT


def test_break_leg_fails_closed_off_the_grid_before_the_break_closes_or_on_a_nan():
    legs = htf_legs(LONG_FRAME, 2, H4)
    t_close = _close_of_entry_bar_opening_at(LONG_FRAME, 6)
    s = _break_setup(LONG_FRAME, 4)
    for bad in (dataclasses.replace(s, window=(s.window[0] + M15, s.window[1])),     # not a trigger.tf bar open
                dataclasses.replace(s, window=(int(_tt(LONG_FRAME)[-1]) + H4, 0)),  # after the frame
                dataclasses.replace(s, window=())):                                 # no window
        lo, hi = impulse_leg(WICK, None, 0, bad, legs, t_close)
        assert math.isnan(lo) and math.isnan(hi)
    lo, hi = impulse_leg(WICK, None, 0, s, legs, int(_tt(LONG_FRAME)[4]) + H4 - 1)     # the break bar not closed
    assert math.isnan(lo) and math.isnan(hi)
    h = LONG_FRAME.copy()
    h.iloc[5, h.columns.get_loc("high")] = np.nan
    lo, hi = impulse_leg(WICK, None, 0, s, htf_legs(h, 2, H4), t_close)
    assert lo == 100.0 and math.isnan(hi)
    assert not_discount(LegDiscount(0.0, 1.0), 1, 104.0, lo, hi) == NOT_DISCOUNT


def _brute_swing(df, size, sign):
    """Per bar k: low (sign +1) / high (sign -1) at j - size of the last j <= k with leg_changes == sign, else nan."""
    h, l = df["high"].to_numpy(float), df["low"].to_numpy(float)
    ch = leg_changes(h, l, size)
    out = []
    for k in range(len(df)):
        js = [j for j in range(k + 1) if ch[j] == sign]
        out.append((l if sign == 1 else h)[js[-1] - size] if js else math.nan)
    return np.array(out)


@pytest.mark.parametrize("tf, size", [("4h", 5), ("1h", 5), ("4h", 2)])
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_htf_legs_matches_the_definition_on_the_fixtures(symbol, tf, size):
    df = pd.read_parquet(DATA / f"{symbol}_{tf}.parquet")
    legs = htf_legs(df, size, TF_MS[tf])
    np.testing.assert_array_equal(legs.swing_lo, _brute_swing(df, size, 1))
    np.testing.assert_array_equal(legs.swing_hi, _brute_swing(df, size, -1))
    assert np.isfinite(legs.swing_lo).sum() > 0 and np.isfinite(legs.swing_hi).sum() > 0


# ---- the engine hook (_Run.arm on a stub run) ----------------------------------------------------------------------

class _Targets:
    """TP stub: TP1 ``rr`` R from the limit, TP2 ``tp2`` (nan = none); logs the limits it is asked for."""

    def __init__(self, rr=2.0, tp2=math.nan):
        self.rr, self.tp2, self.calls = rr, tp2, []

    def pick(self, i, d, px, risk, cl, rng=None):
        self.calls.append(px)
        return px + d * self.rr * risk, self.tp2, ""


def _stub(monkeypatch, recipe, ch, px, legs=None, targets=None, cands=()):
    monkeypatch.setattr(entry_part, "find_zone", lambda cfg, c, i, s, brk: Zone(px + 0.25, px - 0.25, px))
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = recipe, "through", M15, None
    run.ch = ch
    run.funnel, run.cands, run.pending, run.events = Counter(), list(cands), [], []
    run.targets = targets or _Targets()
    if legs is not None:
        run.legs = legs
    return run


def _pin_recipe(block=BLOCK, **filters):
    raw = _with(_path("gen/e1-i6-s3-regime-2"), block)
    raw["filters"].update(filters)
    return parse_recipe(raw)


def _wick_recipe(block=BLOCK, **tp):
    raw = _with(_path("gen/e2-i10-comparator-1"), block)
    raw["trigger"]["swing_len"] = 2
    raw["tp"].update(tp)
    return parse_recipe(raw)


@pytest.mark.parametrize("d, h, l, close, px, armed", [
    (1, LONG_H, LONG_L, 108.5, 104.0, True), (1, LONG_H, LONG_L, 108.5, 107.0, False),
    (1, LONG_H, LONG_L, 108.5, 101.0, False),
    (-1, SHORT_H, SHORT_L, 101.8, 106.0, True), (-1, SHORT_H, SHORT_L, 101.8, 103.0, False),
    (-1, SHORT_H, SHORT_L, 101.8, 109.0, False)])
def test_hook_choch_leg(monkeypatch, d, h, l, close, px, armed):
    """The request's base (pin_sweep, choch, pre_choch_fvg) armed on CHoCH bar i = 5: leg 100 -> 110 (bar 1 before the
    anchor and bar 6 after i not read: either would flip each of these decisions)."""
    ch = _chart(h, l, close)
    run = _stub(monkeypatch, _pin_recipe(), ch, px)
    run.arm(5, _pin_setup(d), None)
    if armed:
        assert dict(run.funnel) == {"ARMED": 1} and len(run.cands) == 1
        (e,) = run.events
        assert (e["kind"], e["t"], e["dir"], e["limit"]) == ("ARMED", int(ch.t[5]), d, px)
    else:
        assert dict(run.funnel) == {NOT_DISCOUNT: 1} and run.cands == [] and run.events == []
    off = _stub(monkeypatch, _pin_recipe(None), ch, px)                    # control: without the key it arms
    off.arm(5, _pin_setup(d), None)
    assert dict(off.funnel) == {"ARMED": 1}
    if armed:
        assert run.events == off.events


@pytest.mark.parametrize("d, frame, k, j_open, px, armed", [
    (1, LONG_FRAME, 4, 6, 104.0, True), (1, LONG_FRAME, 4, 6, 107.0, False), (1, LONG_FRAME, 2, 6, 104.0, False),
    (-1, SHORT_FRAME, 7, 9, 106.0, True), (-1, SHORT_FRAME, 7, 9, 103.0, False)])
def test_hook_break_window_leg(monkeypatch, d, frame, k, j_open, px, armed):
    """The request's new base (htf_wick, structure none, break_window_ob_bb) armed on the entry bar opening at the wick
    candle's close; the forming trigger.tf bar would flip limit 107 (long) / 103 (short) if it were read."""
    t_i = int(_tt(frame)[j_open])
    ch = SimpleNamespace(t=np.array([t_i], dtype=np.int64), c=np.array([108.0 if d == 1 else 101.0]),
                         atr14=np.ones(1), h=np.array([np.nan]), l=np.array([np.nan]))
    s = Setup(d, int(_tt(frame)[k]), 104.0 if d == 1 else 107.0, int(_tt(frame)[k + 1]), 0, 0, 0,
              window=(int(_tt(frame)[k]), int(_tt(frame)[k]) + H4))
    run = _stub(monkeypatch, _wick_recipe(), ch, px, legs=htf_legs(frame, 2, H4))
    run.arm(0, s, None)
    assert dict(run.funnel) == ({"ARMED": 1} if armed else {NOT_DISCOUNT: 1})
    off = _stub(monkeypatch, _wick_recipe(None), ch, px)
    off.arm(0, s, None)
    assert dict(off.funnel) == {"ARMED": 1}


def test_unset_key_never_computes_a_leg(monkeypatch):
    def boom(*a):
        raise AssertionError("leg read with entry.leg_discount unset")

    monkeypatch.setattr(entry_part, "impulse_leg", boom)
    monkeypatch.setattr(entry_part, "not_discount", boom)
    run = _stub(monkeypatch, _pin_recipe(None), _chart(LONG_H, LONG_L, 108.5), 107.0)
    run.arm(5, _pin_setup(1), None)
    assert dict(run.funnel) == {"ARMED": 1} and core._Run.legs is None


def test_hook_reads_the_arming_bar_close(monkeypatch):
    seen = []
    real = entry_part.impulse_leg

    def spy(cfg, ch, i, s, legs, t_close):
        seen.append((i, t_close))
        return real(cfg, ch, i, s, legs, t_close)

    monkeypatch.setattr(entry_part, "impulse_leg", spy)
    ch = _chart(LONG_H, LONG_L, 108.5)
    run = _stub(monkeypatch, _pin_recipe(), ch, 104.0)
    run.arm(5, _pin_setup(1), None)
    assert dict(run.funnel) == {"ARMED": 1} and seen == [(5, int(ch.t[5]) + M15)]


def test_earlier_vetoes_come_first(monkeypatch):
    """A limit the gate would veto (107, retr 0.3) counts the earlier key."""
    ch = _chart(LONG_H, LONG_L, 108.5)
    for recipe, targets, key in ((_pin_recipe(), _Targets(rr=2.0, tp2=999.0), "ARMED"),
                                 (parse_recipe({**_with(_path("gen/e1-i6-s3-regime-2"), BLOCK),
                                                "tp": {**_raw(_path("gen/e1-i6-s3-regime-2"))["tp"],
                                                       "max_rr": 2.5}}), _Targets(rr=3.0), "RR_GT_MAX"),
                                 (parse_recipe({**_with(_path("gen/e1-i6-s3-regime-2"), BLOCK),
                                                "tp": {**_raw(_path("gen/e1-i6-s3-regime-2"))["tp"],
                                                       "single_target": True}}), _Targets(tp2=999.0),
                                  "TP2_PRESENT")):
        run = _stub(monkeypatch, recipe, ch, 107.0 if key != "ARMED" else 104.0, targets=targets)
        run.arm(5, _pin_setup(1), None)
        assert dict(run.funnel) == {key: 1}, key
    run = _stub(monkeypatch, _pin_recipe(), _chart(LONG_H, LONG_L, 106.0), 107.0)     # close below the limit
    run.arm(5, _pin_setup(1), None)
    assert dict(run.funnel) == {"NO_PULLBACK": 1}
    full = [Cand(1, k, 100.0, 99.0, 101.8, 103.0, 0, "x") for k in range(6)]          # max_pending 6
    run = _stub(monkeypatch, _pin_recipe(), ch, 107.0, cands=full)
    run.arm(5, _pin_setup(1), None)
    assert dict(run.funnel) == {"CAP": 1}


def test_a_veto_never_reaches_the_regime_or_kronos(monkeypatch):
    calls = []
    monkeypatch.setattr(core, "vol_regime", lambda *a: calls.append(("regime", a[-1])) or "VOL_REGIME")
    kronos = SimpleNamespace(check=lambda at, d: calls.append(("kronos", at)) or "KRONOS_VETO")
    ch = _chart(LONG_H, LONG_L, 108.5)
    run = _stub(monkeypatch, _pin_recipe(), ch, 107.0)
    run.regime, run.kronos = ("cfg", "ratio", "close"), kronos
    run.arm(5, _pin_setup(1), None)
    assert dict(run.funnel) == {NOT_DISCOUNT: 1} and calls == []
    run = _stub(monkeypatch, _pin_recipe(), ch, 104.0)                             # passes: the regime is next
    run.regime, run.kronos = ("cfg", "ratio", "close"), kronos
    run.arm(5, _pin_setup(1), None)
    assert dict(run.funnel) == {"VOL_REGIME": 1} and calls == [("regime", int(ch.t[5]) + M15)]
    calls.clear()
    run = _stub(monkeypatch, _pin_recipe(), ch, 104.0)
    run.kronos = kronos
    run.arm(5, _pin_setup(1), None)
    assert dict(run.funnel) == {"KRONOS_VETO": 1} and calls == [("kronos", int(ch.t[5]) + M15)]


def test_a_vetoed_setup_takes_no_slot(monkeypatch):
    raw = _with(_path("gen/e1-i6-s3-regime-2"), BLOCK)
    raw["lifecycle"]["max_pending"] = 1
    rec = parse_recipe(raw)
    ch = _chart(LONG_H, LONG_L, 108.5)
    run = _stub(monkeypatch, rec, ch, 107.0)
    run.arm(5, _pin_setup(1), None)                                        # vetoed
    monkeypatch.setattr(entry_part, "find_zone", lambda cfg, c, i, s, brk: Zone(104.25, 103.75, 104.0))
    run.arm(5, _pin_setup(1), None)                                        # the only slot is free
    assert dict(run.funnel) == {NOT_DISCOUNT: 1, "ARMED": 1} and len(run.cands) == 1


def test_run_builds_the_trigger_tf_legs_only_for_the_break_window_zone():
    data = {iv: pd.read_parquet(DATA / f"SOLUSDT_{iv}.parquet") for iv in ("15m", "4h", "1h", "1d")}
    cfg = RunConfig(entry_tf="15m")
    run = core._Run(parse_recipe(_with(_path("wick_4h"), BLOCK)), cfg, data, "SOLUSDT")
    want = htf_legs(data["4h"], 5, H4)
    for a, b in zip(run.legs, want):
        np.testing.assert_array_equal(a, b)
    assert core._Run(load_recipe(_path("wick_4h")), cfg, data, "SOLUSDT").legs is None
    assert core._Run(parse_recipe(_with(_path("sweep_1h"), BLOCK)), cfg, data, "SOLUSDT").legs is None
    assert required_intervals(parse_recipe(_with(_path("wick_4h"), BLOCK)), "15m") == \
        required_intervals(load_recipe(_path("wick_4h")), "15m")


# ---- the engine on the fixtures ------------------------------------------------------------------------------------

def _open_gates(raw):
    """Drop the filters and fvg_body_min, widen the CHoCH window to 12 h and lower tp.min_rr to 1.0 (tp1_at_r off), so
    the pin path also arms on the short fixtures."""
    raw["filters"] = {}
    raw["entry"].pop("fvg_body_min", None)
    if raw["structure"]["kind"] == "choch":
        raw["structure"]["window_h"] = 12
    raw["tp"]["min_rr"] = 1.0
    raw["lifecycle"]["tp1_at_r"] = None
    return raw


def _bos(raw):
    raw["trigger"].update(kind="bos_displacement", wait_bars=None, body_max=None, wick_mult=None, wick_min=None)
    return raw


def _variant(name, block=BLOCK):
    """(recipe, entry TF) of a fixture configuration; ``block`` None = the same recipe without the key."""
    build = {"req1": lambda: _with(_path("gen/e1-i6-s3-regime-2"), block),
             "req1_open": lambda: _open_gates(_with(_path("gen/e1-i6-s3-regime-2"), block)),
             "req2": lambda: _with(_path("gen/e2-i10-comparator-1"), block),
             "req2_open": lambda: _open_gates(_with(_path("gen/e2-i10-comparator-1"), block)),
             "sweep": lambda: _with(_path("sweep_1h"), block),
             "wick": lambda: _with(_path("wick_4h"), block),
             "bos": lambda: _bos(_with(_path("wick_4h"), block))}
    tf = {"req1": "5m", "req1_open": "5m"}.get(name, "15m")
    return parse_recipe(build[name]()), tf


VARIANTS = ["req1", "req1_open", "req2", "req2_open", "sweep", "wick", "bos"]


def _fixture(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


@pytest.mark.parametrize("name, tf", [("gen/e1-i6-s3-regime-2", "5m"), ("gen/e2-i10-comparator-1", "15m"),
                                      ("wick_4h", "15m"), ("sweep_1h", "15m"), ("pin_fvg_touch", "5m")])
def test_off_runs_as_the_base(name, tf):
    """Absent and null: the same recipe, so the same trades, funnel and events; NOT_DISCOUNT never counted."""
    base, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert base == null
    for symbol in SYMBOLS:
        data = _fixture(base, tf, symbol)
        a, b = run_symbol(base, RunConfig(entry_tf=tf), data, symbol), run_symbol(null, RunConfig(entry_tf=tf), data,
                                                                                    symbol)
        assert [_key(x) for x in a.trades] == [_key(x) for x in b.trades] and a.funnel == b.funnel
        assert a.events == b.events and NOT_DISCOUNT not in b.funnel


def _spy(monkeypatch):
    """Log of every gate decision: i, setup, t_close, leg, dir, limit, outcome."""
    log = []
    leg, nd = entry_part.impulse_leg, entry_part.not_discount

    def spy_leg(cfg, ch, i, s, legs, t_close):
        out = leg(cfg, ch, i, s, legs, t_close)
        log.append({"i": i, "s": s, "t_close": int(t_close), "leg": out})
        return out

    def spy_nd(cfg, d, px, lo, hi):
        out = nd(cfg, d, px, lo, hi)
        assert (lo, hi) == log[-1]["leg"] or (math.isnan(lo) or math.isnan(hi))
        log[-1].update(d=d, px=float(px), out=out)
        return out

    monkeypatch.setattr(entry_part, "impulse_leg", spy_leg)
    monkeypatch.setattr(entry_part, "not_discount", spy_nd)
    return log


def _oracle(rec, data, entry_tf, x):
    """The leg and decision of log entry ``x`` from the raw frames, by the definition."""
    s, d = x["s"], x["d"]
    if rec.entry.zone == "break_window_ob_bb":
        df, ms, size = data[rec.trigger.tf], TF_MS[rec.trigger.tf], rec.trigger.swing_len
        tt, h, l = _tt(df), df["high"].to_numpy(float), df["low"].to_numpy(float)
        k = int(np.flatnonzero(tt == s.window[0])[0])
        m = max(j for j in range(len(tt)) if tt[j] + ms <= x["t_close"])
        swing = _brute_swing(df.iloc[:k + 1], size, d)[k]
        lo, hi = (swing, h[k:m + 1].max()) if d == 1 else (l[k:m + 1].min(), swing)
    else:
        df = data[entry_tf]
        tt, h, l = _tt(df), df["high"].to_numpy(float), df["low"].to_numpy(float)
        i = x["i"]
        s_i = min(j for j in range(len(tt)) if tt[j] >= s.anchor_t)
        lo, hi = (s.ext, h[s_i:i + 1].max()) if d == 1 else (l[s_i:i + 1].min(), s.ext)
        assert x["t_close"] == int(tt[i]) + TF_MS[entry_tf]
    if not hi > lo:
        return (lo, hi), NOT_DISCOUNT
    retr = ((hi - x["px"]) if d == 1 else (x["px"] - lo)) / (hi - lo)
    return (lo, hi), None if rec.entry.leg_discount.lo <= retr <= rec.entry.leg_discount.hi else NOT_DISCOUNT


def test_every_gate_decision_is_the_definition_on_the_fixtures(monkeypatch):
    """Each gate check of a run: its leg and decision equal the definition from the raw frames; NOT_DISCOUNT counts the
    vetoes and ARMED the passes (no atr_regime / Kronos); each ARMED event is at its check's bar."""
    seen = Counter()
    log = _spy(monkeypatch)
    for name in VARIANTS:
        rec, tf = _variant(name)
        for symbol in SYMBOLS:
            log.clear()
            data = _fixture(rec, tf, symbol)
            res = run_symbol(rec, RunConfig(entry_tf=tf), data, symbol)
            for x in log:
                leg, out = _oracle(rec, data, tf, x)
                np.testing.assert_array_equal(x["leg"], leg)
                assert x["out"] == out, (name, symbol, x)
            assert res.funnel.get(NOT_DISCOUNT, 0) == sum(x["out"] == NOT_DISCOUNT for x in log)
            assert res.funnel.get("ARMED", 0) == sum(x["out"] is None for x in log)
            assert [e["t"] + TF_MS[tf] for e in res.events if e["kind"] == "ARMED"] == \
                [x["t_close"] for x in log if x["out"] is None]
            leg_kind = "B" if rec.entry.zone == "break_window_ob_bb" else "A"
            seen.update((leg_kind, x["out"]) for x in log)
    for want in (("A", None), ("A", NOT_DISCOUNT), ("B", None), ("B", NOT_DISCOUNT)):
        assert seen[want] > 0, (want, seen)


@pytest.mark.parametrize("name", VARIANTS)
def test_not_discount_counts_exactly_the_setups_the_gate_removes(name):
    """With atr_regime and Kronos off and no cap binding, the run with the key arms the run without it's ARMED limits
    minus NOT_DISCOUNT of them; everything before the gate is unchanged."""
    on, tf = _variant(name)
    off, _ = _variant(name, None)
    for symbol in SYMBOLS:
        data = _fixture(on, tf, symbol)
        a, b = run_symbol(off, RunConfig(entry_tf=tf), data, symbol), run_symbol(on, RunConfig(entry_tf=tf), data,
                                                                                   symbol)
        assert not any(a.funnel.get(k) or b.funnel.get(k) for k in ("CAP", "DUP_OR_CAP")), (name, symbol)
        assert a.funnel["ARMED"] == b.funnel.get("ARMED", 0) + b.funnel.get(NOT_DISCOUNT, 0), (name, symbol)
        armed_off = [e for e in a.events if e["kind"] == "ARMED"]
        armed_on = [e for e in b.events if e["kind"] == "ARMED"]
        assert all(e in armed_off for e in armed_on)
        before = {k: v for k, v in a.funnel.items() if k not in ("ARMED", "FILLED", "SKIPPED", "MISSED", "EXPIRED",
                                                                 "BIAS_FLIP", "OFF_SESSION")}
        assert {k: b.funnel.get(k, 0) for k in before} == before


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per configuration and fixture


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


@pytest.mark.parametrize("name", ["sweep", "req1_open", "wick", "bos", "req2_open"])
def test_decisions_and_trades_do_not_depend_on_later_bars(monkeypatch, name):
    """Both fixtures, >= 20 cuts each on the gate-check bars (and the bar before each) and a grid: truncating every
    interval to the bars closed by a cut leaves the gate checks up to it (leg, limit, outcome), the limits armed by it
    and the trades closed before it as in the full run."""
    rec, tf = _variant(name)
    cfg, entry_ms = RunConfig(entry_tf=tf), TF_MS[tf]
    kinds, log = Counter(), _spy(monkeypatch)

    def view(xs):
        return [(x["t_close"], x["s"], x["d"], x["px"], x["out"], *(None if math.isnan(v) else v for v in x["leg"]))
                for x in xs]

    for symbol in SYMBOLS:
        data = _fixture(rec, tf, symbol)
        t = data[tf].index.to_numpy(np.int64)
        log.clear()
        res = run_symbol(rec, cfg, data, symbol)
        full_log, armed = view(log), [e for e in res.events if e["kind"] == "ARMED"]
        full = [_key(x) for x in res.trades]
        checked = sorted({int(np.searchsorted(t, x[0] - entry_ms)) for x in full_log})
        cuts = _cut_bars(checked, len(t))
        assert len(cuts) >= 20, (symbol, len(cuts))
        for k in cuts:
            cut = int(t[k]) + entry_ms
            log.clear()
            part = run_symbol(rec, cfg, _truncate(data, cut), symbol)
            want = [x for x in full_log if x[0] <= cut]
            assert view(log) == want, (symbol, k)
            assert [e for e in part.events if e["kind"] == "ARMED"] == [e for e in armed if e["t"] <= t[k]]
            assert [x for x in [_key(x) for x in part.trades] if x[2] < t[k]] == [x for x in full if x[2] < t[k]]
            kinds.update(x[4] for x in want if x[0] == cut)
    assert kinds[NOT_DISCOUNT] + kinds[None] > 0, kinds
