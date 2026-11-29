"""Technical indicators written with plain pandas.

pandas-ta is not used: it is hard to install on current Python/numpy versions,
and these formulas are short enough to own and test.
"""

import numpy as np
import pandas as pd


def ema(series, length):
    return series.ewm(span=length, adjust=False, min_periods=length).mean()


def rma(series, length):
    """Wilder's moving average."""
    return series.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()


def rsi(close, length=14):
    delta = close.diff()
    gain = rma(delta.clip(lower=0), length)
    loss = rma(-delta.clip(upper=0), length)
    value = 100 * gain / (gain + loss)
    # A completely flat market has no direction.
    return value.mask((gain + loss) == 0, 50.0)


def stoch_rsi(close, length=14, k=3, d=3):
    value = rsi(close, length)
    low = value.rolling(length).min()
    spread = value.rolling(length).max() - low
    raw = (100 * (value - low) / spread.replace(0, np.nan)).mask(spread == 0, 50.0)
    k_line = raw.rolling(k).mean()
    return k_line, k_line.rolling(d).mean()


def macd(close, fast=12, slow=26, signal=9):
    line = ema(close, fast) - ema(close, slow)
    signal_line = ema(line, signal)
    return line, signal_line, line - signal_line


def true_range(df):
    previous = df["close"].shift()
    return pd.concat(
        [df["high"] - df["low"], (df["high"] - previous).abs(), (df["low"] - previous).abs()],
        axis=1,
    ).max(axis=1)


def atr(df, length=14):
    return rma(true_range(df), length)


def adx(df, length=14):
    """Return (adx, +DI, -DI)."""
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = up.where((up > down) & (up > 0), 0.0)
    minus_dm = down.where((down > up) & (down > 0), 0.0)
    smoothed_range = atr(df, length).replace(0, np.nan)
    plus_di = 100 * rma(plus_dm, length) / smoothed_range
    minus_di = 100 * rma(minus_dm, length) / smoothed_range
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return rma(dx, length), plus_di, minus_di


def bollinger(close, length=20, deviations=2.0):
    """Return (lower, middle, upper)."""
    middle = close.rolling(length).mean()
    band = deviations * close.rolling(length).std(ddof=0)
    return middle - band, middle, middle + band


def obv(df):
    direction = np.sign(df["close"].diff()).fillna(0)
    return (direction * df["volume"]).cumsum()


def pivot_levels(df, window=5, lookback=180):
    """Swing highs and lows confirmed by `window` candles on both sides."""
    recent = df.tail(lookback)
    size = 2 * window + 1
    highs = recent["high"][recent["high"] == recent["high"].rolling(size, center=True).max()]
    lows = recent["low"][recent["low"] == recent["low"].rolling(size, center=True).min()]
    return sorted(set(highs.tolist()) | set(lows.tolist()))


def nearest_levels(levels, price):
    """Return (support below price, resistance above price); either may be None."""
    below = [level for level in levels if level < price]
    above = [level for level in levels if level > price]
    return (max(below) if below else None, min(above) if above else None)
