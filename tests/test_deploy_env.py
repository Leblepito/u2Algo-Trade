"""Plan D review round 2 (M-3): the Binance testnet keys reach only the testnet service.

The paper services keep ``../.env`` (Telegram only); ``exec-15m`` reads ``../.env.testnet`` (its keys and Telegram).
That file is never committed and never in the image's build context.
"""
import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _lines(rel: str) -> list[str]:
    return (ROOT / rel).read_text(encoding="utf-8").splitlines()


def _env_files(compose: str) -> list[str]:
    return [line.split(":", 1)[1].strip() for line in _lines(compose) if line.strip().startswith("env_file:")]


def test_only_the_testnet_service_reads_the_testnet_env_file():
    assert _env_files("deploy/docker-compose.testnet.yml") == ["../.env.testnet"]
    assert _env_files("deploy/docker-compose.paper.yml") == ["../.env"]


def test_the_testnet_env_file_is_never_committed_nor_built_into_the_image():
    assert ".env.testnet" in _lines(".gitignore")
    assert any(fnmatch.fnmatch(".env.testnet", p) for p in _lines(".dockerignore"))
