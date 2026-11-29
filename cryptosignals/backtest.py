"""Replay the strategy over past data with the paper trading rules.

    python -m cryptosignals.backtest                              # daily, 730 days
    python -m cryptosignals.backtest --strategy timeframes/4h.json --days 180

Every day is scored using only candles that had closed by then. Entry, exits
and fees come from the same functions the live paper trades use.
"""

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from . import binance, paper, scoring, timeframes
from .scan import ROOT, load_json

# Large, long-listed coins: less affected by choosing today's busiest coins.
MAJORS = [
    f"{base}USDT"
    for base in "BTC ETH BNB SOL XRP ADA DOGE AVAX LINK DOT LTC BCH TRX ATOM UNI NEAR XLM ETC".split()
]
THRESHOLDS = (60, 65, 70, 75, 80)
DAY = pd.Timedelta(days=1)


def daily_signals(daily, weekly, strategy, first_day):
    """Score each day from `first_day`, seeing only what was closed that day."""
    cfg = strategy["scanner"]
    length = timeframes.DURATION[timeframes.of(strategy)]
    higher = timeframes.DURATION[strategy.get("confirm_timeframe", "1w")]
    # Value traded over the last 24 hours, like the live scanner's filter.
    quote_volume = (daily["close"] * daily["volume"]).rolling(max(1, int(DAY / length)), min_periods=1).sum()
    rows = []
    for i in range(len(daily)):
        day = daily.index[i]
        if day < first_day or i + 1 < cfg["min_daily_candles"]:
            continue
        # The scanner only looks at liquid coins.
        if quote_volume.iloc[i] < cfg["min_quote_volume"]:
            continue
        past = daily.iloc[max(0, i + 1 - cfg["history_days"]) : i + 1]
        closed_weeks = weekly[weekly.index + higher <= day + length]
        result = scoring.analyse(past, closed_weeks, strategy)
        rows.append(
            {
                "date": result["date"],
                "score": result["score"],
                "weekly_agrees": result["weekly_agrees"],
                "atr": result["methods"]["atr"]["values"]["atr"],
                "atr_pct": result["methods"]["atr"]["values"]["atr_pct"],
            }
        )
    return rows


def simulate_trade(signal, hourly, strategy):
    """The trade a signal would have made, or None if it cannot be finished."""
    rules, settings = strategy["rules"], strategy["paper"]
    timeframe = timeframes.of(strategy)
    start = paper.entry_start(signal["date"], timeframe)
    hold = settings["max_hold_days"] * DAY
    window = hourly[(hourly.index >= start) & (hourly.index <= start + hold + DAY)]
    if not len(window) or window.index[0] >= start + timeframes.DURATION[timeframe]:
        return None
    entry = float(window["open"].iloc[0])
    stop, target = paper.levels(entry, signal["atr"], rules)
    found = paper.find_exit(window, stop, target, window.index[0] + hold)
    if not found:
        return None  # still open when the data ends
    time, price, reason = found
    pnl, _ = paper.profit(settings["size_usdt"], entry, float(price), settings["fee_rate"])
    return {"entry_time": window.index[0], "exit_time": time, "reason": reason, "pnl": pnl}


def passes(signal, threshold, rules):
    """The live BUY rule with another score threshold. None means every day."""
    if threshold is None:
        return True
    return (
        signal["score"] >= threshold
        and (signal["weekly_agrees"] or not rules["require_weekly_agreement"])
        and signal["atr_pct"] <= rules["max_atr_pct"]
    )


def run_trades(signals, outcomes, threshold, rules, timeframe="1d"):
    """One running trade per coin, as in live paper trading."""
    trades, busy_until = [], None
    for signal in signals:
        if not passes(signal, threshold, rules):
            continue
        if busy_until is not None and paper.entry_start(signal["date"], timeframe) <= busy_until:
            continue
        trade = outcomes.get(signal["date"])
        if trade:
            trades.append(trade)
            busy_until = trade["exit_time"]
    return trades


def summarise(trades):
    ordered = sorted(trades, key=lambda t: t["exit_time"])
    results = [t["pnl"] for t in ordered]
    count = len(results)
    if not count:
        return {"trades": 0}
    mean = sum(results) / count
    spread = math.sqrt(sum((r - mean) ** 2 for r in results) / max(count - 1, 1))
    total = peak = drawdown = 0.0
    for value in results:
        total += value
        peak = max(peak, total)
        drawdown = max(drawdown, peak - total)
    gains = sum(r for r in results if r > 0)
    losses = -sum(r for r in results if r <= 0)
    reasons = {}
    for trade in ordered:
        reasons[trade["reason"]] = reasons.get(trade["reason"], 0) + 1
    return {
        "trades": count,
        "win_rate": 100 * sum(r > 0 for r in results) / count,
        "average": mean,
        # Rough 95% range; real uncertainty is wider since coins move together.
        "margin": 1.96 * spread / math.sqrt(count),
        "net": total,
        "profit_factor": gains / losses if losses else None,
        "max_drawdown": drawdown,
        "reasons": reasons,
    }


def backtest_coin(job):
    symbol, strategy, days = job
    try:
        warmup = strategy["scanner"]["history_days"]
        timeframe = timeframes.of(strategy)
        daily = binance.klines(symbol, timeframe, days + warmup)
        weekly = binance.klines(symbol, strategy.get("confirm_timeframe", "1w"), days + warmup)
        first_day = daily.index[-1] - days * DAY
        signals = daily_signals(daily, weekly, strategy, first_day)
        if not signals:
            return symbol, None, "not enough history"
        hourly = binance.klines_since(
            symbol, "1h" if timeframe == "1d" else "15m", int(first_day.timestamp() * 1000)
        )
        outcomes = {}
        for signal in signals:
            trade = simulate_trade(signal, hourly, strategy)
            if trade:
                outcomes[signal["date"]] = dict(trade, symbol=symbol, score=signal["score"])
        return symbol, (signals, outcomes), None
    except Exception as error:
        return symbol, None, f"error: {error}"


def report(data, symbols, strategy, days):
    """Results per threshold for one group of coins."""
    chosen = [data[s] for s in symbols if s in data]
    ends = [o["exit_time"] for _, outcomes in chosen for o in outcomes.values()]
    middle = max(ends) - days / 2 * DAY
    table = {}
    for threshold in (None, *THRESHOLDS):
        trades = [
            t for signals, outcomes in chosen
            for t in run_trades(signals, outcomes, threshold, strategy["rules"], timeframes.of(strategy))
        ]
        row = summarise(trades)
        row["first_half"] = summarise([t for t in trades if t["entry_time"] < middle])
        row["second_half"] = summarise([t for t in trades if t["entry_time"] >= middle])
        table["any_day" if threshold is None else str(threshold)] = row
    return {"coins": len(chosen), "thresholds": table}


def print_report(title, result):
    print(f"\n{title} ({result['coins']} coins)")
    print(f"{'SCORE':<9}{'TRADES':>7}{'WIN%':>7}{'AVG':>8}{'+/-':>7}{'NET':>10}{'PF':>6}{'MAXDD':>9}{'1ST AVG':>9}{'2ND AVG':>9}")
    for name, r in result["thresholds"].items():
        if not r["trades"]:
            print(f"{name:<9}{0:>7}")
            continue
        halves = [f"{h['average']:+.2f}" if h["trades"] else "-" for h in (r["first_half"], r["second_half"])]
        factor = f"{r['profit_factor']:.2f}" if r["profit_factor"] is not None else "-"
        print(
            f"{name:<9}{r['trades']:>7}{r['win_rate']:>7.1f}{r['average']:>+8.2f}{r['margin']:>7.2f}"
            f"{r['net']:>+10.1f}{factor:>6}{r['max_drawdown']:>9.1f}{halves[0]:>9}{halves[1]:>9}"
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Backtest the strategy on past data.")
    parser.add_argument("--days", type=int, default=730)
    parser.add_argument("--strategy", default=ROOT / "strategy.json")
    parser.add_argument("--out", default=ROOT / "results")
    args = parser.parse_args(argv)

    strategy = load_json(args.strategy)
    cfg = strategy["scanner"]
    listed = binance.trading_symbols(cfg["quote"])
    current = binance.top_symbols(listed, cfg["top_n"], cfg["min_quote_volume"])
    majors = [s for s in MAJORS if s in listed]
    wanted = list(dict.fromkeys(current + majors))

    data, skipped = {}, {}
    with ProcessPoolExecutor(max_workers=4) as pool:
        jobs = [(s, strategy, args.days) for s in wanted]
        for symbol, found, reason in pool.map(backtest_coin, jobs):
            if found:
                data[symbol] = found
            else:
                skipped[symbol] = reason
            print(f"  {symbol}: {reason or f'{len(found[0])} candles'}", flush=True)

    groups = {
        "Large long-listed coins": report(data, majors, strategy, args.days),
        "Today's most traded coins": report(data, current, strategy, args.days),
    }
    print(f"\nAVG, NET, MAXDD are USDT for {strategy['paper']['size_usdt']} USDT trades, after fees.")
    print("any_day = no score filter (enter whenever free): the baseline to beat.")
    for title, result in groups.items():
        print_report(title, result)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{timeframes.of(strategy)}_v{strategy['version']}"
    path = out / f"backtest_{tag}_{args.days}d.json"
    path.write_text(json.dumps({"groups": groups, "skipped": skipped}, indent=2), encoding="utf-8")
    trades = pd.DataFrame(
        t for signals, outcomes in data.values()
        for t in run_trades(
            signals, outcomes, strategy["rules"]["buy_score"], strategy["rules"], timeframes.of(strategy)
        )
    )
    trades.to_csv(out / f"backtest_trades_{tag}.csv", index=False)
    print(f"\nSaved: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
