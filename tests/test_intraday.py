import pandas as pd

from cryptosignals import cycle, paper, scoring, store, timeframes
from cryptosignals.scan import ROOT, load_json

from test_core import frame, trend
from test_paper import hours
from test_store import LocalDB, result

NOW = pd.Timestamp("2026-01-02 02:07", tz="UTC")


def strategy_for(timeframe):
    return load_json(ROOT / "timeframes" / f"{timeframe}.json")


def signal(symbol, score=80.0, date="2026-01-02 00:00"):
    value = result(symbol, score=score)
    value.update(date=date, methods={"atr": {"score": 0, "values": {"atr": 2.0}}})
    return value


def test_files_match_their_timeframe():
    assert len({strategy_for(t)["name"] for t in timeframes.INTRADAY}) == 3
    for t in timeframes.INTRADAY:
        assert timeframes.of(strategy_for(t)) == t


def test_last_closed_candle():
    assert timeframes.last_closed("2h", NOW) == pd.Timestamp("2026-01-02 00:00", tz="UTC")
    assert timeframes.last_closed("4h", NOW) == pd.Timestamp("2026-01-01 20:00", tz="UTC")
    assert timeframes.last_closed("12h", NOW) == pd.Timestamp("2026-01-01 12:00", tz="UTC")


def test_intraday_signal_date_has_time():
    candles = frame(trend(100, 0.001, 250), "2h")
    answer = scoring.analyse(candles, frame(trend(100, 0.01, 60), "12h"), strategy_for("2h"))
    assert len(answer["date"]) == 16


def test_daily_limit_keeps_best_scores():
    db = LocalDB()
    strategy = strategy_for("2h")
    db.query("INSERT INTO settings (key, value) VALUES ('max_trades_2h', '2')")
    signals = [signal("AAAUSDT", 71), signal("BBBUSDT", 90), signal("CCCUSDT", 80)]
    assert paper.create_trades(db, strategy, signals, NOW) == ["BBBUSDT", "CCCUSDT"]
    assert paper.create_trades(db, strategy, [signal("DDDUSDT")], NOW) == []
    tomorrow = NOW + pd.Timedelta(days=1)
    assert paper.create_trades(db, strategy, [signal("DDDUSDT")], tomorrow) == ["DDDUSDT"]


def test_zero_turns_a_timeframe_off():
    db = LocalDB()
    db.query("INSERT INTO settings (key, value) VALUES ('max_trades_4h', '0')")
    assert paper.create_trades(db, strategy_for("4h"), [signal("AAAUSDT")], NOW) == []
    assert cycle.scan_timeframe(db, "4h", NOW) == (None, None)


def test_late_scan_cannot_enter_in_the_past():
    db = LocalDB()
    strategy = strategy_for("2h")
    store.save_strategy(db, strategy)
    paper.create_trades(db, strategy, [signal("AAAUSDT")], NOW + pd.Timedelta(minutes=45))
    asked = []

    def fetch(symbol, start, interval):
        asked.append((start, interval))
        return hours((100, 101, 99, 100), start=start)

    events, errors = paper.monitor(db, fetch)
    assert not errors and "[2H]" in events[0]
    # The candle closed at 02:00, but the signal was only made at 02:52.
    assert asked == [(pd.Timestamp("2026-01-02 03:00", tz="UTC"), "15m")]
    row = db.query("SELECT entry_date, status FROM paper_trades")[0]
    assert row == {"entry_date": "2026-01-02 03:00", "status": "open"}


def test_prune_keeps_daily_and_recent():
    db = LocalDB()
    old, new = signal("OLDUSDT", date="2025-12-01 00:00"), signal("NEWUSDT")
    store.save_results(db, strategy_for("2h"), [old, new])
    daily = load_json(ROOT / "strategy.json")
    store.save_results(db, daily, [signal("DAYUSDT", date="2025-12-01")])
    cycle.prune(db, NOW)
    kept = {r["symbol"] for r in db.query("SELECT symbol FROM signals")}
    assert kept == {"NEWUSDT", "DAYUSDT"}
