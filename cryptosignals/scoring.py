"""Each method returns (score from -2 to +2, values it looked at)."""

import math

from . import indicators as ind
from . import timeframes


def _last(series, back=0):
    return float(series.iloc[-1 - back])


def _clamp(value):
    return max(-2, min(2, value))


def ema_trend(df):
    price = _last(df["close"])
    e20, e50, e200 = (_last(ind.ema(df["close"], n)) for n in (20, 50, 200))
    if price > e20 > e50 > e200:
        score = 2
    elif price < e20 < e50 < e200:
        score = -2
    elif price > e50 and e20 > e50:
        score = 1
    elif price < e50 and e20 < e50:
        score = -1
    else:
        score = 0
    return score, {"ema20": e20, "ema50": e50, "ema200": e200}


def macd(df):
    line, signal, histogram = ind.macd(df["close"])
    value, trigger = _last(line), _last(signal)
    rising = _last(histogram) > _last(histogram, 1)
    if value > trigger:
        score = 2 if value > 0 and rising else 1
    elif value < trigger:
        score = -2 if value < 0 and not rising else -1
    else:
        score = 0
    return score, {"macd": value, "signal": trigger, "histogram": _last(histogram)}


def adx(df):
    strength, plus_di, minus_di = ind.adx(df)
    value, plus, minus = _last(strength), _last(plus_di), _last(minus_di)
    if math.isnan(value) or value < 20 or plus == minus:
        score = 0
    else:
        size = 2 if value >= 30 else 1
        score = size if plus > minus else -size
    return score, {"adx": value, "plus_di": plus, "minus_di": minus}


def rsi(df):
    series = ind.rsi(df["close"])
    value, previous = _last(series), _last(series, 1)
    if value >= 80:
        score = -2  # very overbought
    elif value >= 70:
        score = -1
    elif value >= 55:
        score = 2 if value > previous else 1
    elif value > 45:
        score = 0
    elif value > 30:
        score = -1
    else:
        score = 1 if value > previous else -1  # oversold and turning up
    return score, {"rsi": value}


def stoch_rsi(df):
    k_line, d_line = ind.stoch_rsi(df["close"])
    k, d = _last(k_line), _last(d_line)
    if k > d:
        score = 2 if k < 30 else (1 if k < 80 else 0)
    elif k < d:
        score = -2 if k > 70 else (-1 if k > 20 else 0)
    else:
        score = 0
    return score, {"k": k, "d": d}


def bollinger(df):
    lower, middle, upper = ind.bollinger(df["close"])
    low, mid, high = _last(lower), _last(middle), _last(upper)
    price = _last(df["close"])
    percent_b = (price - low) / (high - low) if high > low else 0.5
    if percent_b > 1.0:
        score = -1  # stretched above the band
    elif percent_b >= 0.5:
        score = 2 if mid > _last(middle, 5) and percent_b < 0.85 else 1
    elif percent_b >= 0.0:
        score = -1
    else:
        score = 1 if price > _last(df["close"], 1) else -1
    return score, {"lower": low, "middle": mid, "upper": high, "percent_b": percent_b}


def atr(df):
    series = ind.atr(df)
    value, price = _last(series), _last(df["close"])
    percent = 100 * value / price
    expanding = value > _last(series, 5)
    rising = price > _last(df["close"], 5)
    if percent > 15:
        score = -2  # too wild to place a sensible stop
    elif percent > 10:
        score = -1
    elif expanding:
        score = 1 if rising else -1
    else:
        score = 0
    return score, {"atr": value, "atr_pct": percent}


def volume(df):
    average = float(df["volume"].iloc[-21:-1].mean())  # previous 20 days
    ratio = _last(df["volume"]) / average if average > 0 else 0.0
    change = _last(df["close"]) - _last(df["close"], 1)
    direction = (change > 0) - (change < 0)
    size = 2 if ratio >= 2 else (1 if ratio >= 1.2 else 0)
    return direction * size, {"volume_ratio": ratio}


def obv(df):
    series = ind.obv(df)
    average = ind.ema(series, 20)
    value, mean = _last(series), _last(average)
    above = (value > mean) - (value < mean)
    slope = (value > _last(series, 10)) - (value < _last(series, 10))
    return _clamp(above + slope), {"obv": value, "obv_ema20": mean}


def support_resistance(df):
    price = _last(df["close"])
    atr_value = _last(ind.atr(df))
    levels = ind.pivot_levels(df)
    support, resistance = ind.nearest_levels(levels, price)
    score = 0
    if levels and resistance is None:
        score = 2  # above every recent swing level
    else:
        near_support = support is not None and price - support <= atr_value
        near_resistance = resistance is not None and resistance - price <= atr_value
        if near_support and not near_resistance:
            score = 1
        elif near_resistance and not near_support:
            score = -1
        elif support is None and resistance is not None:
            score = -2  # below every recent swing level
    return score, {"support": support, "resistance": resistance}


def fibonacci(df, lookback=90):
    recent = df.tail(lookback)
    high, low = float(recent["high"].max()), float(recent["low"].min())
    if high <= low:
        return 0, {"swing_high": high, "swing_low": low, "retracement": None}
    price = _last(df["close"])
    retracement = (high - price) / (high - low)
    uptrend = recent["high"].idxmax() > recent["low"].idxmin()
    if uptrend:
        if 0.382 <= retracement <= 0.618:
            score = 2 if price > _last(df["close"], 1) else 1
        elif retracement < 0.382:
            score = 1
        elif retracement <= 0.786:
            score = 0
        else:
            score = -1
    else:
        score = -1 if retracement > 0.5 else 0
    return score, {"swing_high": high, "swing_low": low, "retracement": retracement}


def candles(df):
    o, h, low, c = (float(df[name].iloc[-1]) for name in ("open", "high", "low", "close"))
    po, pc = float(df["open"].iloc[-2]), float(df["close"].iloc[-2])
    body = abs(c - o)
    span = h - low
    lower_wick = min(o, c) - low
    upper_wick = h - max(o, c)
    pattern, score = "none", 0
    if pc < po and c > o and c >= po and o <= pc:
        pattern, score = "bullish_engulfing", 2
    elif pc > po and c < o and c <= po and o >= pc:
        pattern, score = "bearish_engulfing", -2
    elif span > 0 and body > 0 and lower_wick >= 2 * body and upper_wick <= body:
        pattern, score = "hammer", 1
    elif span > 0 and body > 0 and upper_wick >= 2 * body and lower_wick <= body:
        pattern, score = "shooting_star", -1
    elif span > 0 and body / span >= 0.7:
        pattern, score = ("strong_green", 1) if c > o else ("strong_red", -1)
    return score, {"pattern": pattern}


def weekly_trend(weekly):
    if len(weekly) < 30:
        return 0, {"weeks": len(weekly), "note": "not enough weekly history"}
    price = _last(weekly["close"])
    e10 = _last(ind.ema(weekly["close"], 10))
    e30 = _last(ind.ema(weekly["close"], 30))
    histogram = ind.macd(weekly["close"])[2]
    momentum = 0
    if len(weekly) >= 35 and not math.isnan(_last(histogram)):
        momentum = 1 if _last(histogram) > 0 else -1
    if price > e10 > e30:
        score = 2 if momentum > 0 else 1
    elif price < e10 < e30:
        score = -2 if momentum < 0 else -1
    elif price > e30:
        score = 1 if momentum > 0 else 0
    else:
        score = -1 if momentum < 0 else 0
    return score, {"weekly_close": price, "weekly_ema10": e10, "weekly_ema30": e30}


DAILY_METHODS = {
    f.__name__: f
    for f in (
        ema_trend, macd, adx, rsi, stoch_rsi, bollinger, atr, volume, obv,
        support_resistance, fibonacci, candles,
    )
}


def _round(value):
    if isinstance(value, float):
        return None if math.isnan(value) else float(f"{value:.8g}")
    return value


def combine(method_scores, weights):
    """Weighted average of -2..+2 scores mapped onto 0..100 (50 is neutral)."""
    total = sum(weights.get(name, 0) for name in method_scores)
    if total <= 0:
        raise ValueError("strategy weights add up to zero")
    average = sum(score * weights.get(name, 0) for name, score in method_scores.items()) / total
    return round((average + 2) / 4 * 100, 1)


def analyse(daily, weekly, strategy):
    """Score one coin from closed candles only.

    For intraday strategies `daily` holds the signal timeframe and `weekly` the
    higher timeframe that has to agree with it.
    """
    results = {name: method(daily) for name, method in DAILY_METHODS.items()}
    results["weekly_trend"] = weekly_trend(weekly)

    score = combine({name: r[0] for name, r in results.items()}, strategy["weights"])
    rules = strategy["rules"]
    weekly_agrees = results["weekly_trend"][0] > 0
    buy = score >= rules["buy_score"] and (weekly_agrees or not rules["require_weekly_agreement"])

    close = _last(daily["close"])
    atr_value = results["atr"][1]["atr"]
    # A very wild coin would need a stop-loss too far away to be useful.
    buy = buy and results["atr"][1]["atr_pct"] <= rules["max_atr_pct"]
    # Indicative only: real entry is the next daily open (Phase 3).
    stop = close - rules["atr_stop_multiple"] * atr_value
    target = close + rules["reward_risk"] * (close - stop)

    return {
        "date": daily.index[-1].strftime(timeframes.date_format(timeframes.of(strategy))),
        "score": score,
        "signal": "BUY" if buy else "NONE",
        "weekly_agrees": weekly_agrees,
        "close": _round(close),
        "stop_loss": _round(stop),
        "take_profit": _round(target),
        "methods": {
            name: {"score": s, "values": {k: _round(v) for k, v in values.items()}}
            for name, (s, values) in results.items()
        },
    }
