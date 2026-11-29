import numpy as np
import pandas as pd
import pytest

from cryptosignals import binance, indicators as ind, scoring
from cryptosignals.scan import ROOT, load_json


def frame(close, freq="D"):
    close = np.asarray(close, dtype=float)
    opening = np.concatenate([[close[0]], close[:-1]])
    return pd.DataFrame(
        {
            "open": opening,
            "high": np.maximum(opening, close) * 1.01,
            "low": np.minimum(opening, close) * 0.99,
            "close": close,
            "volume": np.full(len(close), 1000.0),
        },
        index=pd.date_range("2020-01-01", periods=len(close), freq=freq, tz="UTC"),
    )


@pytest.fixture
def strategy():
    return load_json(ROOT / "strategy.json")


def test_rsi_extremes():
    assert ind.rsi(pd.Series(range(1, 60), dtype=float)).iloc[-1] == pytest.approx(100)
    assert ind.rsi(pd.Series(range(60, 1, -1), dtype=float)).iloc[-1] == pytest.approx(0)
    assert ind.rsi(pd.Series([5.0] * 60)).iloc[-1] == 50


def test_atr_of_constant_range():
    df = frame([100.0] * 60)
    assert ind.atr(df).iloc[-1] == pytest.approx(2.0)


def test_nearest_levels():
    assert ind.nearest_levels([90, 95, 110, 120], 100) == (95, 110)
    assert ind.nearest_levels([90], 100) == (90, None)


def test_forming_candle_is_dropped():
    rows = [[0, "1", "2", "0.5", "1.5", "10", 999], [1000, "1", "2", "0.5", "1.5", "10", 1999]]
    assert len(binance.parse_klines(rows, now_ms=1500)) == 1


def test_symbol_filter():
    symbols = {
        "BTCUSDT": "BTC", "BTCUPUSDT": "BTCUP", "JUPUSDT": "JUP",
        "USDCUSDT": "USDC", "TINYUSDT": "TINY",
    }
    volumes = {"BTCUSDT": 9e9, "BTCUPUSDT": 8e9, "JUPUSDT": 7e9, "USDCUSDT": 6e9, "TINYUSDT": 10}
    tickers = [{"symbol": s, "quoteVolume": str(v)} for s, v in volumes.items()]
    assert binance.select_symbols(symbols, tickers, 100, 5e6) == ["BTCUSDT", "JUPUSDT"]


def test_combine_maps_to_0_100():
    weights = {"a": 1, "b": 3}
    assert scoring.combine({"a": 2, "b": 2}, weights) == 100
    assert scoring.combine({"a": -2, "b": -2}, weights) == 0
    assert scoring.combine({"a": 0, "b": 0}, weights) == 50
    assert scoring.combine({"a": -2, "b": 2}, weights) == 75


def trend(start, step, count):
    t = np.arange(count)
    return start * (1 + step) ** t * (1 + 0.01 * np.sin(t / 3))


def test_uptrend_beats_downtrend(strategy):
    up = scoring.analyse(frame(trend(100, 0.004, 400)), frame(trend(100, 0.02, 80), "W"), strategy)
    down = scoring.analyse(frame(trend(100, -0.004, 400)), frame(trend(100, -0.02, 80), "W"), strategy)
    assert up["score"] > 50 > down["score"]
    assert down["signal"] == "NONE"
    assert up["stop_loss"] < up["close"] < up["take_profit"]
    assert set(up["methods"]) == set(strategy["weights"])
    assert all(-2 <= m["score"] <= 2 for r in (up, down) for m in r["methods"].values())


def test_wild_coin_gets_no_buy(strategy):
    strategy["rules"]["buy_score"] = 0
    up = frame(trend(100, 0.004, 400))
    weekly = frame(trend(100, 0.02, 80), "W")
    assert scoring.analyse(up, weekly, strategy)["signal"] == "BUY"
    strategy["rules"]["max_atr_pct"] = 0.1
    assert scoring.analyse(up, weekly, strategy)["signal"] == "NONE"


def test_weekly_disagreement_blocks_buy(strategy):
    strategy["rules"]["buy_score"] = 0
    result = scoring.analyse(
        frame(trend(100, 0.004, 400)), frame(trend(100, -0.02, 80), "W"), strategy
    )
    assert result["signal"] == "NONE"
