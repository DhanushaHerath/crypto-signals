"""Hourly job: scan any intraday timeframe with a new candle, then check trades.

    python -m cryptosignals.cycle [--notify]

A missed run is made up by the next one: a timeframe is scanned when its newest
finished candle has no saved signals yet.
"""

import argparse
import sys

import pandas as pd

from . import paper, scan, store, telegram, timeframes

KEEP_INTRADAY_SIGNALS = pd.Timedelta(days=14)


def scan_timeframe(db, timeframe, now):
    """Scan one timeframe if due. Return (message or None, error or None)."""
    if store.daily_limit(db, timeframe) == 0:
        return None, None
    strategy = scan.load_json(scan.ROOT / "timeframes" / f"{timeframe}.json")
    date = timeframes.last_closed(timeframe, now).strftime(timeframes.date_format(timeframe))
    done = db.query(
        "SELECT 1 AS done FROM signals WHERE date = ? AND strategy_name = ? "
        "AND strategy_version = ? LIMIT 1",
        [date, strategy["name"], strategy["version"]],
    )
    if done:
        return None, None

    store.save_strategy(db, strategy)
    watchlist = store.manual_symbols(db, scan.load_json(scan.ROOT / "watchlist.json"))
    results, skipped = scan.run(strategy, watchlist)
    results = [r for r in results if r["date"] == date]
    errors = sum(reason.startswith("error:") for reason in skipped.values())
    if not results or errors > len(results):
        return None, f"{timeframe} scan failed ({len(results)} coins, {errors} errors)"

    store.save_results(db, strategy, results)
    created = paper.create_trades(db, strategy, results)
    print(f"{timeframe}: {len(results)} coins, new paper trades: {', '.join(created) or 'none'}")
    if not created:
        return None, None
    chosen = [r for r in results if r["symbol"] in created]
    return telegram.format_new_trades(timeframe, chosen), None


def prune(db, now):
    """Old intraday scans are not needed; trades keep their own copy of the values."""
    cutoff = (now - KEEP_INTRADAY_SIGNALS).strftime("%Y-%m-%d")
    db.query("DELETE FROM signals WHERE strategy_name LIKE 'intraday-%' AND date < ?", [cutoff])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scan intraday timeframes and check trades.")
    parser.add_argument("--notify", action="store_true", help="send changes to Telegram")
    args = parser.parse_args(argv)

    db = store.D1.from_env()
    now = pd.Timestamp.now(tz="UTC")
    messages, errors = [], []
    for timeframe in timeframes.INTRADAY:
        try:
            message, error = scan_timeframe(db, timeframe, now)
        except Exception as problem:  # the other timeframes and open trades still run
            message, error = None, f"{timeframe} scan failed: {problem}"
        messages += [message] if message else []
        errors += [error] if error else []

    events, monitor_errors = paper.monitor(db, paper.market_candles)
    prune(db, now)
    messages += events
    errors += monitor_errors
    for text in messages + errors:
        print(text)
    print(f"{len(messages)} messages, {len(errors)} errors.")
    if args.notify and messages:
        for start in range(0, len(messages), 10):  # Telegram limits message length
            telegram.send("\n\n".join(messages[start : start + 10]))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
