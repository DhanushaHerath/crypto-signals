"""Telegram alerts through a bot."""

import os

import requests


def format_message(results, skipped_count, top=5):
    date = max(r["date"] for r in results)
    buys = [r for r in results if r["signal"] == "BUY"]
    lines = [f"Daily scan {date}", f"{len(results)} coins analysed, {skipped_count} skipped", ""]
    if buys:
        lines.append(f"BUY signals: {len(buys)}")
        for r in buys[:10]:
            lines.append(
                f"- {r['symbol']}  score {r['score']:.1f}\n"
                f"  close {r['close']:.8g} | stop {r['stop_loss']:.8g} | target {r['take_profit']:.8g}"
            )
        if len(buys) > 10:
            lines.append(f"... and {len(buys) - 10} more")
    else:
        lines.append("No BUY signals today.")
    lines += ["", f"Top {top} by score:"]
    lines += [f"{r['symbol']}  {r['score']:.1f}" for r in results[:top]]
    lines += ["", "Paper signals only. Not financial advice."]
    return "\n".join(lines)


def format_new_trades(timeframe, results):
    lines = [f"{timeframe.upper()} signals - new paper trades"]
    for r in results:
        lines.append(
            f"- BUY {r['symbol']}  score {r['score']:.1f}\n"
            f"  close {r['close']:.8g} | stop {r['stop_loss']:.8g} | target {r['take_profit']:.8g}"
        )
    lines.append("Paper signals only. Not financial advice.")
    return "\n".join(lines)


def send(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        raise RuntimeError("missing environment variables: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID")
    # The token is part of the URL, so never let the URL reach an error message or log.
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=30,
        )
    except requests.RequestException as error:
        raise RuntimeError(f"Telegram request failed: {type(error).__name__}") from None
    if not response.ok:
        raise RuntimeError(f"Telegram rejected the message ({response.status_code})")
