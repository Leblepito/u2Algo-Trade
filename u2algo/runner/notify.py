"""Notifiers of the paper runner: ``Telegram`` (Bot API ``sendMessage``, stdlib ``urllib``) and ``LogOnly``.

``from_env`` picks Telegram when both ``TELEGRAM_BOT_TOKEN`` and ``TELEGRAM_CHAT_ID`` are set (non-empty once stripped
of whitespace), otherwise ``LogOnly``. Secrets live only in the environment (``.env.example`` lists the names); error
messages never contain the token, neither raw nor escaped as in a ``repr``.
"""
from __future__ import annotations

import http.client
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
        for form in sorted({self.token, repr(self.token)[1:-1]}, key=len, reverse=True):  # raw, and escaped by repr
            if form:
                msg = msg.replace(form, "<token>")
        return RuntimeError(msg)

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
        except http.client.InvalidURL:                  # its text quotes the URL path, i.e. the token: never shown
            raise self._fail("invalid request URL (spaces or control characters in TELEGRAM_BOT_TOKEN?)") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            raise self._fail(f"{type(e).__name__}: {e}") from None
        if not body.get("ok"):
            raise self._fail(str(body.get("description", body)))


def from_env(environ: Optional[Mapping[str, str]] = None) -> Union[Telegram, LogOnly]:
    env = os.environ if environ is None else environ
    # stripped: a pasted trailing newline or space would put a control character into the request URL
    token, chat = env.get("TELEGRAM_BOT_TOKEN", "").strip(), env.get("TELEGRAM_CHAT_ID", "").strip()
    if token and chat:
        return Telegram(token, chat)
    if token or chat:
        log.warning("only one of TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID is set: notifications are log-only")
    return LogOnly()
