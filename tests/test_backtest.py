import pandas as pd
import pytest

from cryptosignals import backtest, scoring
from cryptosignals.scan import ROOT, load_json

from test_core import frame, trend


@pytest.fixture
def strategy():
    config = load_json(ROOT / "strategy.json")
    config["scanner"]["min_quote_volume"] = 0
    return config


def test_future_candles_do_not_change_past_scores(strategy):
    daily = frame(trend(100, 0.003, 300))
    weekly = frame(trend(100, 0.02, 60), "W")
    first = daily.index[250]
    full = backtest.daily_signals(daily, weekly, strategy, first)
    cut = backtest.daily_signals(daily.iloc[:271], weekly, strategy, first)
    assert len(cut) == 21 and full[:21] == cut


def test_unfinished_week_is_not_used(strategy, monkeypatch):
    daily = frame(trend(100, 0.003, 230))
    weekly = frame(trend(100, 0.02, 60), "7D")
    seen = []
    original = scoring.analyse

    def spy(past, weeks, config):
        seen.append((past.index[-1], weeks.index[-1]))
        return original(past, weeks, config)

    monkeypatch.setattr(backtest.scoring, "analyse", spy)
    backtest.daily_signals(daily, weekly, strategy, daily.index[220])
    for day, week_open in seen:
        assert week_open + pd.Timedelta(days=7) <= day + pd.Timedelta(days=1)


def test_one_running_trade_per_coin(strategy):
    signals = [
        {"date": f"2026-01-0{d}", "score": 90, "weekly_agrees": True, "atr_pct": 5}
        for d in range(1, 6)
    ]
    stamp = lambda d: pd.Timestamp(f"2026-01-0{d} 05:00", tz="UTC")
    outcomes = {s["date"]: {"exit_time": stamp(i + 3), "pnl": 1} for i, s in enumerate(signals)}
    # The first trade exits on Jan 3, so the next entry is the signal of Jan 3.
    trades = backtest.run_trades(signals, outcomes, 70, strategy["rules"])
    assert [t["exit_time"].day for t in trades] == [3, 5, 7]


def test_trade_uses_paper_rules(strategy):
    start = pd.Timestamp("2026-01-02", tz="UTC")
    hourly = pd.DataFrame(
        [(100, 101, 99, 100), (100, 107, 99, 105)], columns=["open", "high", "low", "close"],
        index=pd.date_range(start, periods=2, freq="h"),
    )
    trade = backtest.simulate_trade({"date": "2026-01-01", "atr": 2.0}, hourly, strategy)
    assert trade["reason"] == "take_profit"
    assert trade["pnl"] == pytest.approx(5.794)


def test_summary():
    trades = [{"exit_time": i, "pnl": p, "reason": "x"} for i, p in enumerate([10, -3, -4, 5])]
    result = backtest.summarise(trades)
    assert (result["net"], result["max_drawdown"], result["win_rate"]) == (8, 7, 50)
    assert result["profit_factor"] == pytest.approx(15 / 7)
