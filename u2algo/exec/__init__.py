"""Order execution for the runner's events (Plan D: Binance USD-M testnet; mainnet stays locked).

- ``sizing``: pure position sizing and exchange-filter rounding (no I/O).
- ``exchange``: the ``Exchange`` protocol, the ccxt Binance USD-M testnet adapter (``pip install .[exec]``), the
  mainnet lock and the client order ids.
- ``fake``: ``FakeExchange``, an in-memory ``Exchange`` for executor tests.
"""
