"""Paper trading: simulated trades only, no orders are ever sent to Binance.

    python -m cryptosignals.paper [--notify]     # open, check and close trades

Each check replays the closed hourly candles since entry, so a missed or late
run does not change the outcome.
"""

import argparse
import json
import sys

import pandas as pd

from . import binance, store, telegram, timeframes


def create_trades(db, strategy, results, now=None):
    """Add pending trades for the best BUY signals. Return the new symbols."""
    key = [strategy["name"], strategy["version"]]
    now = now or pd.Timestamp.now(tz="UTC")
    today = db.query(
        "SELECT count(*) AS n FROM paper_trades WHERE strategy_name = ? "
        "AND substr(created_at, 1, 10) = ?",
        [strategy["name"], now.strftime("%Y-%m-%d")],
    )[0]["n"]
    room = store.daily_limit(db, timeframes.of(strategy)) - today
    created = []
    for result in sorted(results, key=lambda r: r["score"], reverse=True):
        if len(created) >= room:
            break
        if result["signal"] != "BUY":
            continue
        # One running trade per coin, and never the same signal twice.
        busy = db.query(
            "SELECT id FROM paper_trades WHERE symbol = ? AND strategy_name = ? "
            "AND strategy_version = ? AND (status != 'closed' OR signal_date = ?)",
            [result["symbol"], *key, result["date"]],
        )
        if busy:
            continue
        db.query(
            "INSERT INTO paper_trades (symbol, strategy_name, strategy_version, signal_date, "
            "score, indicators, size_usdt, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                result["symbol"], *key, result["date"], result["score"],
                json.dumps(result["methods"]), strategy["paper"]["size_usdt"], _stamp(now),
            ],
        )
        created.append(result["symbol"])
    return created


def entry_start(signal_date, timeframe="1d"):
    """The open of the candle after the signal candle (UTC)."""
    return pd.Timestamp(signal_date, tz="UTC") + timeframes.DURATION[timeframe]


def first_possible_entry(trade, timeframe):
    """Daily trades enter at the next daily open. Intraday scans can run late, so
    those never enter at a price from before the signal was actually produced."""
    start = entry_start(trade["signal_date"], timeframe)
    if timeframe != "1d" and trade["created_at"]:
        created = pd.Timestamp(trade["created_at"], tz="UTC")
        start = max(start, created.ceil(timeframes.DURATION["15m"]))
    return start


def levels(entry, atr, rules):
    stop = entry - rules["atr_stop_multiple"] * atr
    return stop, entry + rules["reward_risk"] * (entry - stop)


def find_exit(candles, stop, target, deadline):
    """First exit in hourly candles as (time, price, reason), or None."""
    for time, candle in candles.iterrows():
        if time >= deadline:
            return time, candle["open"], "time_limit"
        # If one candle touches both levels the order is unknown: assume the loss.
        if candle["low"] <= stop:
            return time, min(candle["open"], stop), "stop_loss"  # a gap fills lower
        if candle["high"] >= target:
            return time, max(candle["open"], target), "take_profit"
    return None


def profit(size, entry, exit_price, fee_rate):
    """Return (net P/L, total fees) in USDT, with a fee on each side."""
    quantity = size / entry
    fees = fee_rate * (size + quantity * exit_price)
    return quantity * (exit_price - entry) - fees, fees


def stats(db, name, version):
    row = db.query(
        "SELECT count(*) AS closed, coalesce(sum(pnl_usdt > 0), 0) AS wins, "
        "coalesce(sum(pnl_usdt), 0) AS net FROM paper_trades "
        "WHERE status = 'closed' AND strategy_name = ? AND strategy_version = ?",
        [name, version],
    )[0]
    return row["closed"], row["wins"], row["net"]


def _stamp(time):
    return time.strftime("%Y-%m-%d %H:%M")


def _config(db, trade):
    """A trade always follows the rules of the strategy version that created it."""
    rows = db.query(
        "SELECT config FROM strategies WHERE name = ? AND version = ?",
        [trade["strategy_name"], trade["strategy_version"]],
    )
    return json.loads(rows[0]["config"])


def _update(db, trade, candles, config):
    """Open and/or close one trade. Return the messages for what changed."""
    label = timeframes.of(config).upper()
    events = []
    if trade["status"] == "pending":
        first = candles.iloc[0]
        entry = float(first["open"])
        atr = json.loads(trade["indicators"])["atr"]["values"]["atr"]
        stop, target = levels(entry, atr, config["rules"])
        opened = candles.index[0]
        db.query(
            "UPDATE paper_trades SET status = 'open', entry_date = ?, entry_price = ?, "
            "stop_loss = ?, take_profit = ? WHERE id = ? AND status = 'pending'",
            [_stamp(opened), entry, stop, target, trade["id"]],
        )
        events.append(
            f"PAPER OPEN {trade['symbol']} [{label}]\n"
            f"entry {entry:.8g} | stop {stop:.8g} | target {target:.8g}"
        )
    else:
        entry, stop, target = trade["entry_price"], trade["stop_loss"], trade["take_profit"]
        opened = pd.Timestamp(trade["entry_date"], tz="UTC")

    deadline = opened + pd.Timedelta(days=config["paper"]["max_hold_days"])
    found = find_exit(candles, stop, target, deadline)
    if found:
        time, price, reason = found
        price = float(price)
        pnl, fees = profit(trade["size_usdt"], entry, price, config["paper"]["fee_rate"])
        db.query(
            "UPDATE paper_trades SET status = 'closed', exit_date = ?, exit_price = ?, "
            "exit_reason = ?, fees_usdt = ?, pnl_usdt = ? WHERE id = ? AND status = 'open'",
            [_stamp(time), price, reason, fees, pnl, trade["id"]],
        )
        closed, wins, net = stats(db, trade["strategy_name"], trade["strategy_version"])
        events.append(
            f"PAPER CLOSE {trade['symbol']} [{label}] ({reason})\n"
            f"exit {price:.8g} | P/L {pnl:+.2f} USDT\n"
            f"{label} total: {closed} closed, {wins} wins, {closed - wins} losses, "
            f"accuracy {100 * wins / closed:.0f}%, net {net:+.2f} USDT"
        )
    return events


def monitor(db, fetch):
    """Check every unfinished trade. `fetch(symbol, start, interval)` gives candles.

    Return (messages, errors); one failing coin does not stop the others.
    """
    events, errors = [], []
    for trade in db.query("SELECT * FROM paper_trades WHERE status != 'closed' ORDER BY id"):
        try:
            config = _config(db, trade)
            timeframe = timeframes.of(config)
            if trade["status"] == "pending":
                start = first_possible_entry(trade, timeframe)
            else:
                start = pd.Timestamp(trade["entry_date"], tz="UTC")
            candles = fetch(trade["symbol"], start, "1h" if timeframe == "1d" else "15m")
            if len(candles):
                events += _update(db, trade, candles, config)
        except Exception as error:
            errors.append(f"{trade['symbol']}: {error}")
    return events, errors


def market_candles(symbol, start, interval):
    return binance.klines_since(symbol, interval, int(start.timestamp() * 1000))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Open, check and close paper trades.")
    parser.add_argument("--notify", action="store_true", help="send changes to Telegram")
    args = parser.parse_args(argv)
    events, errors = monitor(store.D1.from_env(), market_candles)
    for text in events + errors:
        print(text)
    print(f"{len(events)} changes, {len(errors)} errors.")
    if args.notify and events:
        for start in range(0, len(events), 10):  # Telegram limits message length
            telegram.send("\n\n".join(events[start : start + 10]))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
