"""Notifiers of the paper runner: ``Telegram`` (Bot API ``sendMessage``, stdlib ``urllib``) and ``LogOnly``.

``from_env`` picks Telegram when both ``TELEGRAM_BOT_TOKEN`` and ``TELEGRAM_CHAT_ID`` are set (non-empty), otherwise
``LogOnly``. Secrets live only in the environment (``.env.example`` lists the names); error messages never contain the
token.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from typing import Mapping, Optional, Union

log = logging.getLogger("u2algo.runner")
API = "https://api.telegram.org"
TIMEOUT_S = 15


class LogOnly:
    def send(self, text: str) -> None:
        log.info("notify (log only): %s", text)


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self.token, self.chat_id = token, chat_id

    def _fail(self, what: str) -> RuntimeError:
        msg = f"telegram sendMessage failed: {what}"
        return RuntimeError(msg.replace(self.token, "<token>") if self.token else msg)

    def send(self, text: str) -> None:
        """POST ``text`` to the chat; RuntimeError (token redacted) when the request fails or the API says not ok."""
        req = urllib.request.Request(f"{API}/bot{self.token}/sendMessage", method="POST",
                                     data=json.dumps({"chat_id": self.chat_id, "text": text}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
                body = json.loads(resp.read())
        except urllib.error.HTTPError as e:              # the API answers errors with HTTP 4xx and a JSON description
            try:
                what = f"HTTP {e.code} {json.loads(e.read()).get('description', '')}"
            except (OSError, ValueError, AttributeError):
                what = f"HTTP {e.code}"
            raise self._fail(what) from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise self._fail(f"{type(e).__name__}: {e}") from None
        if not body.get("ok"):
            raise self._fail(str(body.get("description", body)))


def from_env(environ: Optional[Mapping[str, str]] = None) -> Union[Telegram, LogOnly]:
    env = os.environ if environ is None else environ
    token, chat = env.get("TELEGRAM_BOT_TOKEN", ""), env.get("TELEGRAM_CHAT_ID", "")
    if token and chat:
        return Telegram(token, chat)
    if token or chat:
        log.warning("only one of TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID is set: notifications are log-only")
    return LogOnly()
