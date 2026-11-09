"""The active-pool optimisation of u2algo/smc/luxalgo.analyze must give results identical to the unmodified port
(tests/reference/luxalgo_ref.py, a frozen copy of the vendored file before the optimisation)."""
import dataclasses
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests.reference import luxalgo_ref as ref
from u2algo.smc import luxalgo as fast

DATA = Path(__file__).parent / "data"


def _walk(seed: int, n: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    c = 100 + np.cumsum(rng.normal(0, 1, n))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 0.6, n)
    l = np.minimum(o, c) - rng.uniform(0, 0.6, n)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c},
                        index=pd.Index(np.arange(n, dtype=np.int64) * 180_000, name="t"))


def _same(df: pd.DataFrame, auto: bool) -> None:
    a = fast.analyze(df, fast.LuxConfig(fvg_auto_threshold=auto))
    b = ref.analyze(df, ref.LuxConfig(fvg_auto_threshold=auto))
    assert dataclasses.asdict(a) == dataclasses.asdict(b)


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("auto", [False, True])
def test_identical_on_random_walks(seed, auto):
    _same(_walk(seed, 4000), auto)


@pytest.mark.parametrize("name", ["SOLUSDT_15m", "XRPUSDT_15m", "SOLUSDT_1h"])
def test_identical_on_fixture_data(name):
    df = pd.read_parquet(DATA / f"{name}.parquet")
    _same(df, False)
    _same(df, True)
