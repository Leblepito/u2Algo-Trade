"""Paper runner (spec §3): replays the champion recipe on live closed klines at each entry-TF close, keeps virtual
positions in ``state/paper.sqlite`` and notifies Telegram. No exchange keys, no orders, unless ``--exec testnet``
(``u2algo.exec``: Binance USD-M testnet orders, ``state/exec.sqlite``).

- ``paper``: one wake (``step``) and the wake schedule.
- ``state``: the sqlite store (events, positions, per-symbol marks).
- ``notify``: ``Telegram`` (``TELEGRAM_BOT_TOKEN`` / ``TELEGRAM_CHAT_ID``) or ``LogOnly``; ``OncePer`` for the
  executor's repeated alerts.
- ``report``: the daily summary and the paper-vs-backtest drift report.
- ``python -m u2algo.runner --recipe PATH --tf TF [--symbols CSV] [--once] [--exec {off,testnet}]``;
  ``python -m u2algo.runner report {--daily,--drift} ...``. Operations (scheduling, switching champion):
  ``docs/runner.md``.
"""
