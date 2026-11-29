"""Public Binance market data. No API key is used."""

import time

import pandas as pd
import requests

# Market-data-only host. api.binance.com rejects some regions (including the
# US-hosted GitHub Actions runners used later), this host serves the same data.
BASE_URL = "https://data-api.binance.vision"

DAY_MS = 86_400_000
STABLE_AND_PEGGED = {
    "USDT", "USDC", "BUSD", "TUSD", "FDUSD", "DAI", "USDP", "USDD", "PYUSD",
    "USDE", "USD1", "USDS", "XUSD", "RLUSD", "BFUSD", "USDR", "GUSD", "FRAX",
    "EUR", "EURI", "AEUR", "GBP", "AUD", "TRY", "BRL", "JPY",
    "PAXG", "XAUT",
}
LEVERAGED_SUFFIXES = ("UP", "DOWN", "BULL", "BEAR")

_session = requests.Session()


def _get(path, params=None, retries=4):
    for attempt in range(retries):
        try:
            response = _session.get(BASE_URL + path, params=params, timeout=30)
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)
            continue
        if response.status_code in (418, 429) or response.status_code >= 500:
            if attempt < retries - 1:
                time.sleep(int(response.headers.get("Retry-After", 2 ** attempt)))
                continue
        response.raise_for_status()
        return response.json()


def trading_symbols(quote="USDT"):
    """Return {symbol: base asset} for every spot pair that is trading now."""
    info = _get("/api/v3/exchangeInfo")
    return {
        s["symbol"]: s["baseAsset"]
        for s in info["symbols"]
        if s["quoteAsset"] == quote and s["status"] == "TRADING"
    }


def is_leveraged(base, all_bases):
    """BTCUP is leveraged because BTC exists; JUP is not."""
    return any(
        base.endswith(suffix) and base[: -len(suffix)] in all_bases
        for suffix in LEVERAGED_SUFFIXES
    )


def select_symbols(symbols, tickers, top_n, min_quote_volume):
    """Pick the most traded pairs, without stablecoins and leveraged tokens."""
    bases = set(symbols.values())
    candidates = []
    for ticker in tickers:
        base = symbols.get(ticker["symbol"])
        if base is None or base in STABLE_AND_PEGGED or is_leveraged(base, bases):
            continue
        volume = float(ticker["quoteVolume"])
        if volume >= min_quote_volume:
            candidates.append((volume, ticker["symbol"]))
    candidates.sort(reverse=True)
    return [symbol for _, symbol in candidates[:top_n]]


def top_symbols(symbols, top_n, min_quote_volume):
    return select_symbols(symbols, _get("/api/v3/ticker/24hr"), top_n, min_quote_volume)


def parse_klines(rows, now_ms):
    """Turn raw klines into a frame, dropping the candle that is still forming."""
    closed = [r for r in rows if r[6] < now_ms]
    frame = pd.DataFrame(
        [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in closed],
        columns=["time", "open", "high", "low", "close", "volume"],
    )
    frame["time"] = pd.to_datetime(frame["time"], unit="ms", utc=True)
    columns = ["open", "high", "low", "close", "volume"]
    frame[columns] = frame[columns].astype(float)
    return frame.set_index("time")


def klines(symbol, interval, days):
    """Closed candles for roughly the last `days` days, oldest first."""
    return klines_since(symbol, interval, int(time.time() * 1000) - days * DAY_MS)


def klines_since(symbol, interval, start):
    """Closed candles from `start` (milliseconds) until now, oldest first."""
    now_ms = int(time.time() * 1000)
    rows = []
    while True:
        batch = _get(
            "/api/v3/klines",
            {"symbol": symbol, "interval": interval, "startTime": start, "limit": 1000},
        )
        rows.extend(batch)
        if len(batch) < 1000:
            return parse_klines(rows, now_ms)
        start = batch[-1][0] + 1
