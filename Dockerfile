# u2Algo Trade runner image (VPS deploy spec docs/superpowers/specs/2026-11-12-vps-binance-deploy-design.md).
# Runtime deps only: no torch / Kronos, no dev tools; ccxt (.[exec]) for --exec testnet. No exchange keys in the image:
# the testnet service reads them from its environment (docs/deploy-vps.md, Phase 2); the paper services place no orders.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 U2ALGO_CACHE=/data/cache
WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY u2algo ./u2algo
RUN pip install --no-cache-dir ".[exec]"
COPY recipes ./recipes
RUN useradd --create-home --uid 10001 u2algo \
 && mkdir -p /state/5m /state/15m /state/exec-15m /state/fwd-5m-all /state/fwd-5m-kronos /state/fwd-15m-levels /state/fwd-5m-regime /data/cache \
 && chown -R u2algo:u2algo /state /data
USER u2algo
CMD ["python", "-m", "u2algo.runner", "--help"]
