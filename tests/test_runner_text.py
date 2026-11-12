"""Paper notifications carry the u2Algo tag (VPS deploy spec 2026-11-12: they share the efloud Telegram chat)."""
from u2algo.runner.paper import text


def test_notification_is_tagged_u2algo_paper():
    ev = {"kind": "CLOSED", "dir": 1, "symbol": "BTCUSDT", "t": 1_700_000_000_000, "r": 1.5, "why": "TP2",
          "entry": 100.0}
    msg = text(ev, "e2-i8-s2-levels-1", "15m")
    assert msg.startswith("[u2Algo paper e2-i8-s2-levels-1 15m] BTCUSDT LONG CLOSED: +1.50 R (TP2)")
