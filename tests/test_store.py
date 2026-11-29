"""D1 is SQLite, so the same SQL is checked against an in-memory database."""

import sqlite3

import pytest

from cryptosignals import store, telegram
from cryptosignals.scan import ROOT, load_json


class LocalDB:
    def __init__(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))

    def query(self, sql, params=()):
        return [dict(row) for row in self.connection.execute(sql, list(params)).fetchall()]


def result(symbol="SOLUSDT", signal="BUY", source="scanner", score=75.0):
    return {
        "symbol": symbol, "source": source, "date": "2026-01-01", "score": score,
        "signal": signal, "weekly_agrees": True, "close": 10.0, "stop_loss": 9.0,
        "take_profit": 12.0, "methods": {},
    }


@pytest.fixture
def strategy():
    return load_json(ROOT / "strategy.json")


def test_live_trading_is_off_by_default():
    rows = LocalDB().query("SELECT value FROM settings WHERE key = 'live_trading_enabled'")
    assert rows == [{"value": "false"}]


def test_rerun_replaces_signal(strategy):
    db = LocalDB()
    store.save_results(db, strategy, [result(score=71)])
    store.save_results(db, strategy, [result(score=80)])
    assert db.query("SELECT score FROM signals") == [{"score": 80.0}]


def test_switched_off_coin_stays_off(strategy):
    db = LocalDB()
    assert store.manual_symbols(db, ["btcusdt"]) == ["BTCUSDT"]
    db.query("UPDATE coins SET active = 0 WHERE symbol = 'BTCUSDT'")
    assert store.manual_symbols(db, ["BTCUSDT"]) == []


def test_scanner_does_not_override_manual(strategy):
    db = LocalDB()
    store.manual_symbols(db, ["SOLUSDT"])
    store.save_results(db, strategy, [result()])
    assert db.query("SELECT source FROM coins") == [{"source": "manual"}]


def test_strategy_change_needs_new_version(strategy):
    db = LocalDB()
    store.save_strategy(db, strategy)
    store.save_strategy(db, strategy)
    strategy["rules"]["buy_score"] = 65
    with pytest.raises(RuntimeError):
        store.save_strategy(db, strategy)
    strategy["version"] += 1
    store.save_strategy(db, strategy)


def test_message():
    text = telegram.format_message([result(), result("XRPUSDT", "NONE", score=40)], 2)
    assert "BUY signals: 1" in text and "SOLUSDT" in text
    assert "No BUY signals" in telegram.format_message([result(signal="NONE")], 0)


def test_telegram_error_hides_token(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")

    def fail(url, **kwargs):
        raise telegram.requests.ConnectionError(url)

    monkeypatch.setattr(telegram.requests, "post", fail)
    with pytest.raises(RuntimeError) as error:
        telegram.send("hi")
    assert "secret-token" not in str(error.value)
