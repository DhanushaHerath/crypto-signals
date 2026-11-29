import pandas as pd
import pytest

from cryptosignals import paper, store
from cryptosignals.scan import ROOT, load_json

from test_store import LocalDB, result

START = pd.Timestamp("2026-01-02", tz="UTC")


def hours(*rows, start=START):
    """Rows of (open, high, low, close)."""
    return pd.DataFrame(
        list(rows), columns=["open", "high", "low", "close"],
        index=pd.date_range(start, periods=len(rows), freq="h"),
    )


@pytest.fixture
def setup():
    db = LocalDB()
    strategy = load_json(ROOT / "strategy.json")
    store.save_strategy(db, strategy)
    signal = result()
    signal["methods"] = {"atr": {"score": 0, "values": {"atr": 2.0}}}
    assert paper.create_trades(db, strategy, [signal, result("XRPUSDT", "NONE")]) == ["SOLUSDT"]
    return db, strategy, signal


def trade(db):
    return db.query("SELECT * FROM paper_trades")[0]


def run(db, candles):
    return paper.monitor(db, lambda symbol, start, interval: candles[candles.index >= start])


def test_no_second_trade_while_one_is_running(setup):
    db, strategy, signal = setup
    assert paper.create_trades(db, strategy, [dict(signal, date="2026-01-02")]) == []


def test_entry_is_next_daily_open(setup):
    db = setup[0]
    candles = hours((99, 99, 99, 99), (100, 101, 99, 100), start=START - pd.Timedelta(hours=1))
    events, errors = run(db, candles)
    row = trade(db)
    assert not errors and len(events) == 1
    assert (row["status"], row["entry_price"]) == ("open", 100)
    assert (row["stop_loss"], row["take_profit"]) == (97, 106)


@pytest.mark.parametrize(
    "candle, reason, price",
    [
        ((100, 101, 96, 98), "stop_loss", 97),
        ((95, 96, 94, 95), "stop_loss", 95),  # gap below the stop
        ((100, 107, 99, 105), "take_profit", 106),
        ((100, 107, 96, 100), "stop_loss", 97),  # both touched: assume the loss
    ],
)
def test_exits(setup, candle, reason, price):
    db = setup[0]
    run(db, hours((100, 101, 99, 100), candle))
    row = trade(db)
    assert (row["status"], row["exit_reason"], row["exit_price"]) == ("closed", reason, price)


def test_time_limit_after_seven_days(setup):
    db = setup[0]
    flat = [(100, 101, 99, 100)] * (7 * 24)
    run(db, hours(*flat))
    assert trade(db)["status"] == "open"
    run(db, hours(*flat, (102, 103, 101, 102)))
    row = trade(db)
    assert (row["exit_reason"], row["exit_price"]) == ("time_limit", 102)


def test_profit_includes_both_fees():
    pnl, fees = paper.profit(100, 100, 106, 0.001)
    assert fees == pytest.approx(0.206)
    assert pnl == pytest.approx(5.794)


def test_close_message_has_totals_and_rerun_changes_nothing(setup):
    db = setup[0]
    candles = hours((100, 107, 99, 105))
    events, _ = run(db, candles)
    assert "1 closed, 1 wins, 0 losses" in events[-1]
    assert run(db, candles) == ([], [])


def test_waits_until_entry_candle_exists(setup):
    db = setup[0]
    assert run(db, hours((1, 1, 1, 1), start=START - pd.Timedelta(days=1))) == ([], [])
    assert trade(db)["status"] == "pending"
