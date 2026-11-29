"""Daily scan.

    python -m cryptosignals.scan                 # top coins + watchlist
    python -m cryptosignals.scan --symbols SOLUSDT BNBUSDT
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import binance, paper, scoring, store, telegram, timeframes

ROOT = Path(__file__).resolve().parent.parent


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def analyse_symbol(symbol, strategy, from_watchlist):
    """Return (result, None) or (None, reason it was skipped)."""
    cfg = strategy["scanner"]
    timeframe = timeframes.of(strategy)
    daily = binance.klines(symbol, timeframe, cfg["history_days"])
    if len(daily) < cfg["min_daily_candles"]:
        return None, f"only {len(daily)} {timeframe} candles"
    age = pd.Timestamp.now(tz="UTC") - daily.index[-1]
    if age >= 2 * timeframes.DURATION[timeframe]:
        return None, "data is stale"
    higher = strategy.get("confirm_timeframe", "1w")
    weekly = binance.klines(symbol, higher, cfg["history_days"])
    result = scoring.analyse(daily, weekly, strategy)
    atr_pct = result["methods"]["atr"]["values"]["atr_pct"]
    if not from_watchlist and atr_pct < cfg["min_atr_pct"]:
        return None, "price barely moves (looks pegged)"
    result["symbol"] = symbol
    result["source"] = "manual" if from_watchlist else "scanner"
    return result, None


def run(strategy, watchlist, only=None):
    cfg = strategy["scanner"]
    listed = binance.trading_symbols(cfg["quote"])
    manual = {s.upper() for s in watchlist}
    if only:
        wanted = [s.upper() for s in only]
    else:
        scanned = binance.top_symbols(listed, cfg["top_n"], cfg["min_quote_volume"])
        wanted = list(dict.fromkeys(sorted(manual) + scanned))

    skipped = {s: "not trading on Binance" for s in wanted if s not in listed}
    wanted = [s for s in wanted if s in listed]

    def job(symbol):
        try:
            return symbol, analyse_symbol(symbol, strategy, symbol in manual)
        except Exception as error:  # one bad coin must not stop the whole scan
            return symbol, (None, f"error: {error}")

    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for symbol, (result, reason) in pool.map(job, wanted):
            if result:
                results.append(result)
            else:
                skipped[symbol] = reason
    results.sort(key=lambda r: r["score"], reverse=True)
    return results, skipped


def print_table(title, rows):
    print(f"\n{title}")
    print(f"{'COIN':<14}{'SCORE':>6}  {'SIGNAL':<7}{'WEEKLY':<7}{'CLOSE':>14}{'STOP':>14}{'TARGET':>14}")
    for r in rows:
        print(
            f"{r['symbol']:<14}{r['score']:>6.1f}  {r['signal']:<7}"
            f"{'yes' if r['weekly_agrees'] else 'no':<7}"
            f"{r['close']:>14.8g}{r['stop_loss']:>14.8g}{r['take_profit']:>14.8g}"
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scan Binance for swing-trade signals.")
    parser.add_argument("--symbols", nargs="+", help="analyse only these pairs")
    parser.add_argument("--strategy", default=ROOT / "strategy.json")
    parser.add_argument("--watchlist", default=ROOT / "watchlist.json")
    parser.add_argument("--out", default=ROOT / "results")
    parser.add_argument("--db", action="store_true", help="save results to Cloudflare D1")
    parser.add_argument("--notify", action="store_true", help="send a Telegram summary")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    strategy = load_json(args.strategy)
    watchlist = load_json(args.watchlist)
    db = None
    if args.db:
        db = store.D1.from_env()
        store.save_strategy(db, strategy)
        watchlist = store.manual_symbols(db, watchlist)
    results, skipped = run(strategy, watchlist, args.symbols)
    if not results:
        print("No coins could be analysed.")
        for symbol, reason in skipped.items():
            print(f"  {symbol}: {reason}")
        return 1

    count = strategy["scanner"]["suggest_count"]
    print_table(f"Top {count} by score", results[:count])
    manual = [r for r in results if r["source"] == "manual"]
    if manual and not args.symbols:
        print_table("Watchlist", manual)
    buys = sum(r["signal"] == "BUY" for r in results)
    print(f"\nAnalysed {len(results)} coins, {buys} BUY signals, {len(skipped)} skipped.")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    date = max(r["date"] for r in results)
    path = out / f"signals_{timeframes.of(strategy)}_{date.replace(':', '')}.json"
    path.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "strategy": {"name": strategy["name"], "version": strategy["version"]},
                "results": results,
                "skipped": skipped,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved: {path}")
    # A scan where most coins errored must not look like a quiet market.
    errors = sum(reason.startswith("error:") for reason in skipped.values())
    if errors > len(results):
        print(f"Too many errors ({errors}); nothing was published.")
        return 1
    if db:
        store.save_results(db, strategy, results)
        print("Saved to D1.")
        created = paper.create_trades(db, strategy, results)
        print(f"New paper trades: {', '.join(created) or 'none'}")
    if args.notify:
        telegram.send(telegram.format_message(results, len(skipped)))
        print("Telegram message sent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
