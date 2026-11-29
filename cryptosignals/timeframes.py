"""Candle lengths and per-timeframe settings."""

import pandas as pd

DURATION = {
    "15m": pd.Timedelta(minutes=15),
    "1h": pd.Timedelta(hours=1),
    "2h": pd.Timedelta(hours=2),
    "4h": pd.Timedelta(hours=4),
    "12h": pd.Timedelta(hours=12),
    "1d": pd.Timedelta(days=1),
    "1w": pd.Timedelta(days=7),
}
INTRADAY = ("2h", "4h", "12h")
# Most new paper trades per UTC day; the dashboard can change these (0 = off).
DEFAULT_LIMITS = {"2h": 3, "4h": 3, "12h": 2, "1d": 10}


def of(strategy):
    """The daily strategy file predates the setting, so 1d is the default."""
    return strategy.get("timeframe", "1d")


def date_format(timeframe):
    return "%Y-%m-%d" if timeframe == "1d" else "%Y-%m-%d %H:%M"


def last_closed(timeframe, now):
    """Open time of the newest finished candle. Binance aligns these to UTC."""
    length = DURATION[timeframe]
    return now.floor(length) - length
