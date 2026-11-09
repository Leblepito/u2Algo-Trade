"""Close forecasts behind one protocol, the Kronos-small model and a disk cache.

``Forecaster.predict_close(symbol, tf, ctx_df, pred_len, sample_count, seed) -> float``: the predicted close of the
``pred_len``-th ``tf`` bar after the last bar of ``ctx_df`` (closed bars, index ``t`` = int64 open ms ascending, float
columns ``open, high, low, close`` and optionally ``volume``).

``KronosForecaster`` runs ``NeoQuasar/Kronos-small`` with ``NeoQuasar/Kronos-Tokenizer-base`` on the CPU
(``max_context`` 512) from the ``external/Kronos`` submodule. The weights download from Hugging Face into its cache on
the first prediction and stay loaded. ``torch.manual_seed(seed)`` runs before every predict; the forecast is Kronos'
mean over ``sample_count`` sampled paths (``T`` 1.0, ``top_p`` 0.9).

Torch runs on ``torch_threads()`` intra-op threads: torch's default (the physical cores) shared by the
``u2algo.engine.worker.MAX_WORKERS`` symbol processes of a backtest, each with its own model (research machine, 4
processes, lookback 256, sample_count 1: 5.9 s per forecast at torch's 14 threads each, 3.9 s at 3).

``CachedForecaster`` wraps any forecaster with the disk cache
``{root}/{symbol}/{tf}/{t_last}_{lookback}_{pred_len}_{sample_count}_{seed}.json`` (``t_last`` = open ms of the last
context bar, ``lookback`` = context length). ``default_forecaster()`` = Kronos behind ``data/kronos``, once per process.
"""
from __future__ import annotations

import functools
import json
import os
import sys
from pathlib import Path
from typing import Protocol

import pandas as pd

from u2algo.timeframes import TF_MS

MODEL = "NeoQuasar/Kronos-small"
TOKENIZER = "NeoQuasar/Kronos-Tokenizer-base"
MAX_CONTEXT = 512
KRONOS_SRC = Path(__file__).resolve().parents[2] / "external" / "Kronos"
DEFAULT_CACHE = Path("data/kronos")
COLUMNS = ("open", "high", "low", "close", "volume")


class Forecaster(Protocol):
    def predict_close(self, symbol: str, tf: str, ctx_df: pd.DataFrame, pred_len: int, sample_count: int,
                      seed: int) -> float: ...


def future_opens(t_last: int, tf: str, pred_len: int) -> list[int]:
    """Open times (ms) of the ``pred_len`` ``tf`` bars after the bar opened at ``t_last``."""
    return [t_last + k * TF_MS[tf] for k in range(1, pred_len + 1)]


def _stamps(ms) -> pd.Series:
    """Kronos time features read ``.dt`` of a datetime Series (UTC, naive)."""
    return pd.Series(pd.to_datetime(list(ms), unit="ms"))


@functools.cache
def torch_threads() -> int:
    """Torch threads per process: torch's default divided among the symbol workers (at least 1), read once per process,
    before ``KronosForecaster`` changes it."""
    import torch

    from u2algo.engine.worker import MAX_WORKERS          # here: the worker imports this module through the engine
    return max(1, torch.get_num_threads() // MAX_WORKERS)


class KronosForecaster:
    """Kronos-small on the CPU; the models load on the first prediction and are kept."""

    def __init__(self) -> None:
        self._predictor = None

    def _load(self):
        if self._predictor is None:
            import torch

            torch.set_num_threads(torch_threads())
            if str(KRONOS_SRC) not in sys.path:
                sys.path.append(str(KRONOS_SRC))
            from model import Kronos, KronosPredictor, KronosTokenizer     # external/Kronos/model

            tokenizer = KronosTokenizer.from_pretrained(TOKENIZER)
            model = Kronos.from_pretrained(MODEL)
            self._predictor = KronosPredictor(model, tokenizer, device="cpu", max_context=MAX_CONTEXT)
        return self._predictor

    def predict_close(self, symbol: str, tf: str, ctx_df: pd.DataFrame, pred_len: int, sample_count: int,
                      seed: int) -> float:
        if not 0 < len(ctx_df) <= MAX_CONTEXT:
            raise ValueError(f"Kronos context of {len(ctx_df)} bars; expected 1..{MAX_CONTEXT}")
        import torch

        predictor = self._load()
        t = ctx_df.index.to_numpy(dtype="int64")
        x = ctx_df[[c for c in COLUMNS if c in ctx_df.columns]].reset_index(drop=True)
        torch.manual_seed(seed)
        pred = predictor.predict(x, _stamps(t), _stamps(future_opens(int(t[-1]), tf, pred_len)), pred_len, T=1.0,
                                 top_p=0.9, sample_count=sample_count, verbose=False)
        return float(pred["close"].iloc[-1])


class CachedForecaster:
    """``inner``'s forecasts, each computed once and kept as a JSON file under ``root``."""

    def __init__(self, inner: Forecaster, root: Path):
        self.inner, self.root = inner, Path(root)

    def path(self, symbol: str, tf: str, ctx_df: pd.DataFrame, pred_len: int, sample_count: int, seed: int) -> Path:
        if not symbol:
            raise ValueError("the Kronos forecast cache needs a symbol (run_symbol(..., symbol=...))")
        return self.root / symbol / tf / f"{int(ctx_df.index[-1])}_{len(ctx_df)}_{pred_len}_{sample_count}_{seed}.json"

    def predict_close(self, symbol: str, tf: str, ctx_df: pd.DataFrame, pred_len: int, sample_count: int,
                      seed: int) -> float:
        p = self.path(symbol, tf, ctx_df, pred_len, sample_count, seed)
        if p.exists():
            return float(json.loads(p.read_text(encoding="utf-8"))["pred_close"])
        pred = float(self.inner.predict_close(symbol, tf, ctx_df, pred_len, sample_count, seed))
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"symbol": symbol, "tf": tf, "t_last": int(ctx_df.index[-1]),
                                   "lookback": len(ctx_df), "pred_len": pred_len, "sample_count": sample_count,
                                   "seed": seed, "pred_close": pred}, allow_nan=False), encoding="utf-8")
        os.replace(tmp, p)
        return pred


@functools.cache
def default_forecaster() -> CachedForecaster:
    """Kronos-small behind the ``data/kronos`` cache; one instance (one model load) per process."""
    return CachedForecaster(KronosForecaster(), DEFAULT_CACHE)
