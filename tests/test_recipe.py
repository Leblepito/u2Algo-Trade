from pathlib import Path
import pytest
import yaml
from u2algo.recipe import Lifecycle, Recipe, diff_recipes, load_recipe, recipe_hash

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]


def _raw(name):
    return yaml.safe_load((ROOT / "recipes" / f"{name}.yaml").read_text(encoding="utf-8"))


def _load(tmp_path, raw):
    p = tmp_path / "r.yaml"
    p.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return load_recipe(p)


@pytest.mark.parametrize("name", RECIPES)
def test_ported_recipes_load(name):
    r = load_recipe(ROOT / "recipes" / f"{name}.yaml")
    assert isinstance(r, Recipe) and r.name == name and isinstance(r.lifecycle, Lifecycle)
    assert r.lifecycle == Lifecycle(expiry_h=24.0, max_hold_h=36.0, tp1_close_pct=50.0, move_sl_to_be=True,
                                    max_pending=6)


def test_ported_recipe_values():
    w, s, p = (load_recipe(ROOT / "recipes" / f"{n}.yaml") for n in ("wick_4h", "sweep_1h", "pin_fvg_ce"))
    assert (w.trigger.kind, w.trigger.tf, w.trigger.wait_bars, w.sl.buffer_atr, w.tp.pool) == \
        ("htf_wick", "4h", 6, 0.5, ("OB", "BB", "FVG"))
    assert (s.structure.kind, s.structure.window_h, s.sl.buffer_pct, s.filters.bias_1d.len) == ("choch", 12.0, 0.1, 25)
    assert (p.trigger.sweep_tf, p.trigger.disp_bars, p.entry.price, p.tp.pick, p.tp.source_tf, p.tp.min_rr) == \
        ("15m", 4, "ce", "nearest_strict", "15m", 1.8)
    assert p.filters.bias_1d is None


def test_unknown_key_rejected(tmp_path):
    raw = _raw("wick_4h")
    raw["foo"] = 1
    with pytest.raises(ValueError, match="foo"):
        _load(tmp_path, raw)


def test_error_lists_every_problem(tmp_path):
    raw = _raw("sweep_1h")
    raw["trigger"]["bar"] = 2
    del raw["tp"]["min_rr"]
    raw["entry"]["price"] = "half"
    with pytest.raises(ValueError) as e:
        _load(tmp_path, raw)
    assert all(s in str(e.value) for s in ("trigger.bar", "tp.min_rr", "entry.price", "half"))


def test_bad_enum_rejected(tmp_path):
    raw = _raw("wick_4h")
    raw["entry"]["price"] = "half"
    with pytest.raises(ValueError, match="entry.price"):
        _load(tmp_path, raw)


@pytest.mark.parametrize("edit, msg", [
    (lambda r: r["structure"].update(kind="none", window_h=None), "entry.zone"),        # choch_ob needs a CHoCH
    (lambda r: r["sl"].update(buffer_atr=0.5), "buffer"),                              # both buffers set
    (lambda r: r["sl"].update(buffer_pct=None), "buffer"),                             # no buffer set
    (lambda r: r["trigger"].update(wait_bars=6), "trigger.wait_bars"),                  # htf_wick-only parameter
    (lambda r: r["structure"].update(window_h=None), "structure.window_h"),             # choch needs its window
    (lambda r: r["lifecycle"].update(tp1_close_pct=150), "lifecycle.tp1_close_pct"),
    (lambda r: r["lifecycle"].update(max_pending=True), "lifecycle.max_pending"),       # bool is not an int
    (lambda r: r["tp"].update(pool=["OB", "XX"]), "tp.pool"),
])
def test_inconsistent_recipes_rejected(tmp_path, edit, msg):
    raw = _raw("sweep_1h")
    edit(raw)
    with pytest.raises(ValueError, match=msg):
        _load(tmp_path, raw)


def test_recipe_hash_is_stable_and_tracks_logic(tmp_path):
    a, b = (load_recipe(ROOT / "recipes" / "wick_4h.yaml") for _ in range(2))
    h = recipe_hash(a)
    assert h == recipe_hash(b) and len(h) == 12 and all(ch in "0123456789abcdef" for ch in h)
    raw = _raw("wick_4h")
    raw["tp"]["min_rr"] = 2.0
    assert recipe_hash(_load(tmp_path, raw)) != h
    raw = _raw("wick_4h")
    raw["name"] = "wick_4h_copy"                                   # the hash identifies the logic, not the label
    assert recipe_hash(_load(tmp_path, raw)) == h


def test_diff_recipes():
    w, s = (load_recipe(ROOT / "recipes" / f"{n}.yaml") for n in ("wick_4h", "sweep_1h"))
    d = diff_recipes(w, s)
    assert ("trigger.kind", "htf_wick", "htf_sweep") in d
    assert ("name", "wick_4h", "sweep_1h") in d
    assert [p for p, _, _ in d] == sorted(p for p, _, _ in d)
    assert diff_recipes(w, w) == []
    p = load_recipe(ROOT / "recipes" / "pin_fvg_touch.yaml")
    assert ("filters.bias_1d", {"len": 25}, None) in diff_recipes(w, p)
