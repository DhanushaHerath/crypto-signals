"""Guided setup: check each key, then store it as a GitHub Actions secret.

Run it yourself in a terminal:  python setup_secrets.py
Copy each value, then press Enter: it is read from the Windows clipboard, so
nothing has to be pasted. Values are not printed or written to any file.
"""

import re
import subprocess
import sys

import requests

from cryptosignals.store import D1

REPO = "DhanushaHerath/crypto-signals"
DATABASE_ID = "a869ade2-a437-4433-8bff-ee0f42523af9"


def read_clipboard():
    done = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
        capture_output=True, text=True, errors="replace",
    )
    return done.stdout.strip()


def ask(label, pattern):
    """Ask until the copied value has the expected shape."""
    while True:
        input(f"{label}: COPY it, then just press Enter here (do not paste)...")
        value = read_clipboard()
        if re.fullmatch(pattern, value):
            print(f"  received {len(value)} characters")
            return value
        print(
            f"  the clipboard does not hold a {label} ({len(value)} characters). "
            "Copy only that value and try again, or Ctrl+C to stop."
        )


def telegram_call(token, method, payload=None):
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/{method}", json=payload or {}, timeout=30
        )
        body = response.json()
    except (requests.RequestException, ValueError):
        return None  # the error text would contain the token, so it is not shown
    return body.get("result") if body.get("ok") else None


def find_chat_id(updates):
    """Chat id of the newest private message sent to the bot."""
    for update in reversed(updates or []):
        chat = update.get("message", {}).get("chat", {})
        if chat.get("type") == "private":
            return str(chat["id"])
    return None


def set_secret(name, value):
    subprocess.run(["gh", "secret", "set", name, "-R", REPO], input=value, text=True, check=True)


def telegram_setup():
    print("\n== Telegram ==")
    print("Get the token from @BotFather (/newbot).")
    while True:
        token = ask("Bot token", r"\d+:[A-Za-z0-9_-]{30,}")
        bot = telegram_call(token, "getMe")
        if bot:
            break
        print("  Telegram did not accept this token.")
    print(f"  bot found: @{bot['username']}")
    while True:
        input(f"Open @{bot['username']} in Telegram, press Start, send 'hi', then press Enter here...")
        chat_id = find_chat_id(telegram_call(token, "getUpdates"))
        if chat_id:
            break
        print("  No message found yet. Send another message to the bot.")
    if telegram_call(token, "sendMessage", {"chat_id": chat_id, "text": "Setup OK"}) is None:
        sys.exit("Could not send the test message.")
    print("  test message sent - check Telegram")
    set_secret("TELEGRAM_BOT_TOKEN", token)
    set_secret("TELEGRAM_CHAT_ID", chat_id)


def cloudflare_setup():
    print("\n== Cloudflare ==")
    print("Account ID: dash.cloudflare.com > Workers & Pages.")
    print("Token: My Profile > API Tokens > Create Custom Token > Account / D1 / Edit.")
    while True:
        account = ask("Account ID", r"[0-9a-f]{32}")
        token = ask("API token", r"[A-Za-z0-9_-]{30,}")
        try:
            D1(account, DATABASE_ID, token).query("SELECT value FROM settings")
            break
        except (RuntimeError, requests.RequestException) as error:
            print(f"  Cloudflare check failed: {error}")
    print("  database reachable")
    set_secret("CLOUDFLARE_ACCOUNT_ID", account)
    set_secret("CLOUDFLARE_API_TOKEN", token)
    set_secret("D1_DATABASE_ID", DATABASE_ID)


def main():
    telegram_setup()
    cloudflare_setup()
    print("\nSecrets now in the repository:")
    subprocess.run(["gh", "secret", "list", "-R", REPO], check=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
