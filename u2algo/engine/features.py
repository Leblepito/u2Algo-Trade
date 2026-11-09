"""Disk cache of LuxAlgo ``analyze`` results (spec §2.3: structure/OB/FVG features per (symbol, TF) computed once).

``cached_analyze`` pickles a ``LuxResult`` at ``root / f"{key}.pkl"``; ``feature_key`` = symbol, interval, first and
last bar open time, bar count, a digest of the frame content (``frame_digest``, so revised bars never read stale
features) and ``config_hash`` (the ``LuxConfig`` fields plus a digest of the vendored ``luxalgo.py`` source, so an
edited port never reads stale features). The engine (``chart.build``) uses the cache only when the
``U2ALGO_FEATURES`` environment variable names a directory and the caller passes symbol + interval; the backtest CLI
sets it to ``data/features`` for its workers unless already set (empty = off). Unit runs stay uncached.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import warnings
from dataclasses import asdict
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from u2algo.smc import luxalgo
from u2algo.smc.luxalgo import LuxConfig, LuxResult, analyze

ENV = "U2ALGO_FEATURES"
DEFAULT_ROOT = Path("data/features")
_LUX_SOURCE = hashlib.sha256(Path(luxalgo.__file__).read_bytes()).hexdigest()


def root() -> Optional[Path]:
    """The feature-cache directory from ``U2ALGO_FEATURES`` (read at call time); None when unset or empty."""
    value = os.environ.get(ENV)
    return Path(value) if value else None


def frame_digest(df: pd.DataFrame) -> str:
    """blake2b over the open times and OHLC of ``df`` (also the in-process chart memo key)."""
    h = hashlib.blake2b(digest_size=20)
    h.update(df.index.to_numpy(dtype=np.int64).tobytes())
    for k in ("open", "high", "low", "close"):
        h.update(df[k].to_numpy(dtype=float).tobytes())
    return h.hexdigest()


def config_hash(cfg: LuxConfig) -> str:
    blob = json.dumps({"cfg": asdict(cfg), "luxalgo": _LUX_SOURCE}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def feature_key(symbol: str, interval: str, df: pd.DataFrame, cfg: LuxConfig) -> str:
    t = df.index
    return f"{symbol}_{interval}_{int(t[0])}_{int(t[-1])}_{len(df)}_{frame_digest(df)[:16]}_{config_hash(cfg)}"


def cached_analyze(df: pd.DataFrame, cfg: LuxConfig, key: str, root: Path) -> LuxResult:
    """``analyze(df, cfg)``, read from / written to ``root / f"{key}.pkl"`` (atomic write; an unreadable file is
    recomputed with a warning; a write the OS denies — Windows: another process holds the entry open — leaves the cache
    as it is and returns the in-memory result with a warning)."""
    path = Path(root) / f"{key}.pkl"
    if path.exists():
        try:
            with path.open("rb") as f:
                lux = pickle.load(f)
            if isinstance(lux, LuxResult):
                return lux
            raise TypeError(f"holds {type(lux).__name__}, not LuxResult")
        except Exception as e:  # noqa: BLE001 — any unreadable cache entry is rebuilt, never trusted
            warnings.warn(f"feature cache: unreadable {path} ({e!r}); recomputing", RuntimeWarning, stacklevel=2)
    lux = analyze(df, cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with tmp.open("wb") as f:
        pickle.dump(lux, f, protocol=pickle.HIGHEST_PROTOCOL)
    try:
        os.replace(tmp, path)
    except PermissionError as e:
        tmp.unlink(missing_ok=True)
        warnings.warn(f"feature cache: could not write {path} ({e!r}); using the in-memory result", RuntimeWarning,
                      stacklevel=2)
    return lux


def lux(df: pd.DataFrame, cfg: LuxConfig, symbol: str = "", interval: str = "") -> LuxResult:
    """``analyze(df, cfg)`` through the disk cache when it is enabled and the frame is identified."""
    where = root()
    if where is None or not symbol or not interval or len(df) == 0:
        return analyze(df, cfg)
    return cached_analyze(df, cfg, feature_key(symbol, interval, df, cfg), where)
