import numpy as np
import pandas as pd
from u2algo.smc.luxalgo import LuxConfig, analyze


def test_analyze_runs_on_random_walk():
    rng = np.random.default_rng(0)
    c = 100 + np.cumsum(rng.normal(0, 1, 2000))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 0.5, 2000)
    l = np.minimum(o, c) - rng.uniform(0, 0.5, 2000)
    df = pd.DataFrame({"open": o, "high": h, "low": l, "close": c},
                      index=pd.Index(np.arange(2000, dtype=np.int64) * 900_000, name="t"))
    res = analyze(df, LuxConfig())
    assert len(res.breaks) > 0 and len(res.swing_obs) + len(res.internal_obs) > 0
