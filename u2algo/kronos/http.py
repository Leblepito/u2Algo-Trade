"""Kronos forecasts over HTTP (docs/superpowers/specs/2026-11-13-forward-kronos-ab-design.md).

The forward runners' image has no torch. A separate ``kronos`` service holds the model (``default_forecaster()``:
Kronos-small on the CPU behind its disk cache) and answers ``POST /predict_close``. ``HttpForecaster`` is the runner
side: the ``Forecaster`` protocol (``u2algo.kronos.predictor``) that ``filters.kronos`` calls when a setup arms.

- Request: ``{symbol, tf, pred_len, sample_count, seed, index: [open ms...], columns: [...], rows: [[...]...]}``
  (the context frame as ``ctx_df.index``, its columns and its values).
- Reply: ``{"pred_close": float}``, or HTTP 4xx/5xx with ``{"error": text}``.

Fail-closed: any failure on the client side raises ``ForecastUnavailable``. The engine run of that symbol then fails,
the runner logs and alerts it, and no setup arms without a forecast.

usage (kronos service): python -m u2algo.kronos.http --port 8000
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional

import pandas as pd

URL_ENV = "U2ALGO_KRONOS_URL"
PATH = "/predict_close"
TIMEOUT_S = 300.0                        # a cold model load plus 5 sampled paths on one CPU
log = logging.getLogger("u2algo.kronos.http")


class ForecastUnavailable(RuntimeError):
    pass


class MissingKronosUrl(RuntimeError):
    pass


class HttpForecaster:
    """``Forecaster`` over HTTP: one POST per forecast (the server caches)."""

    def __init__(self, url: str, timeout: float = TIMEOUT_S):
        self.url, self.timeout = url.rstrip("/"), timeout

    def __repr__(self) -> str:
        return f"HttpForecaster({self.url})"

    def predict_close(self, symbol: str, tf: str, ctx_df: pd.DataFrame, pred_len: int, sample_count: int,
                      seed: int) -> float:
        body = {"symbol": symbol, "tf": tf, "pred_len": int(pred_len), "sample_count": int(sample_count),
                "seed": int(seed), "index": [int(t) for t in ctx_df.index], "columns": [str(c) for c in ctx_df.columns],
                "rows": [[float(v) for v in row] for row in ctx_df.to_numpy()]}
        req = urllib.request.Request(self.url + PATH, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return float(json.loads(r.read())["pred_close"])
        except urllib.error.HTTPError as e:
            raise ForecastUnavailable(f"kronos {symbol} {tf}: HTTP {e.code}: {e.read()[:200]!r}") from None
        except (OSError, ValueError, KeyError) as e:
            raise ForecastUnavailable(f"kronos {symbol} {tf}: {type(e).__name__}: {e}") from None


def forecaster_for(recipe) -> Optional[HttpForecaster]:
    """The engine's forecaster for ``recipe``: None without ``filters.kronos``, else ``HttpForecaster($URL_ENV)``;
    ``MissingKronosUrl`` when that variable is unset."""
    if getattr(recipe.filters, "kronos", None) is None:
        return None
    url = os.environ.get(URL_ENV, "").strip()
    if not url:
        raise MissingKronosUrl(f"recipe {recipe.name!r} uses filters.kronos: set {URL_ENV} (e.g. http://kronos:8000)")
    return HttpForecaster(url)


def make_server(host: str, port: int, forecaster) -> HTTPServer:
    """A single-threaded server (one forecast at a time) answering ``POST /predict_close`` with ``forecaster``."""

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, code: int, obj: dict) -> None:
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):                                              # noqa: N802 - http.server API
            if self.path != PATH:
                return self._reply(404, {"error": f"unknown path {self.path}"})
            try:
                b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                ctx = pd.DataFrame(b["rows"], columns=b["columns"], index=pd.Index(b["index"], dtype="int64"))
                args = (b["symbol"], b["tf"], ctx, int(b["pred_len"]), int(b["sample_count"]), int(b["seed"]))
            except (ValueError, KeyError, TypeError) as e:
                return self._reply(400, {"error": f"bad request: {type(e).__name__}: {e}"})
            try:
                return self._reply(200, {"pred_close": float(forecaster.predict_close(*args))})
            except Exception as e:                                      # noqa: BLE001 - reported to the client
                log.exception("forecast %s %s failed", b.get("symbol"), b.get("tf"))
                return self._reply(500, {"error": f"{type(e).__name__}: {e}"})

        def log_message(self, fmt, *a):                                 # quiet: one line per forecast at INFO
            log.info("%s %s", self.address_string(), fmt % a)

    return HTTPServer((host, port), Handler)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m u2algo.kronos.http", description="Kronos forecast server")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from u2algo.kronos.predictor import default_forecaster
    srv = make_server(a.host, a.port, default_forecaster())
    log.info("kronos forecast server on %s:%d (model loads on the first request)", a.host, a.port)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
