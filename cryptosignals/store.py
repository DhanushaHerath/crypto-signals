"""Cloudflare D1 storage over its HTTP API."""

import json
import os

import requests

from . import timeframes

REQUIRED_ENV = ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "D1_DATABASE_ID")


class D1:
    def __init__(self, account_id, database_id, token):
        self.url = (
            f"https://api.cloudflare.com/client/v4/accounts/{account_id}"
            f"/d1/database/{database_id}/query"
        )
        self.headers = {"Authorization": f"Bearer {token}"}

    @classmethod
    def from_env(cls):
        missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
        if missing:
            raise RuntimeError("missing environment variables: " + ", ".join(missing))
        return cls(
            os.environ["CLOUDFLARE_ACCOUNT_ID"],
            os.environ["D1_DATABASE_ID"],
            os.environ["CLOUDFLARE_API_TOKEN"],
        )

    def query(self, sql, params=()):
        response = requests.post(
            self.url, headers=self.headers, json={"sql": sql, "params": list(params)}, timeout=30
        )
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not response.ok or not body.get("success"):
            raise RuntimeError(f"D1 query failed ({response.status_code}): {body.get('errors')}")
        return body["result"][0].get("results", [])


# The functions below take any object with query(sql, params) -> list of dicts.


def manual_symbols(db, seed):
    """Add the watchlist file to the database, then return the active manual coins.

    A coin switched off in the database stays off even if the file still lists it.
    """
    for symbol in seed:
        db.query(
            "INSERT INTO coins (symbol, source) VALUES (?, 'manual') "
            "ON CONFLICT (symbol) DO UPDATE SET source = 'manual'",
            [symbol.upper()],
        )
    rows = db.query("SELECT symbol FROM coins WHERE source = 'manual' AND active = 1")
    return [row["symbol"] for row in rows]


def daily_limit(db, timeframe):
    """Most new paper trades per day for a timeframe, as set on the dashboard."""
    rows = db.query("SELECT value FROM settings WHERE key = ?", [f"max_trades_{timeframe}"])
    return int(rows[0]["value"]) if rows else timeframes.DEFAULT_LIMITS[timeframe]


def save_strategy(db, strategy):
    """Record this strategy version. Changed settings need a new version number."""
    config = json.dumps(strategy, sort_keys=True)
    key = [strategy["name"], strategy["version"]]
    rows = db.query("SELECT config FROM strategies WHERE name = ? AND version = ?", key)
    if not rows:
        db.query("INSERT INTO strategies (name, version, config) VALUES (?, ?, ?)", key + [config])
    elif rows[0]["config"] != config:
        raise RuntimeError(
            f"strategy.json changed but version is still {strategy['version']}; increase it"
        )


def save_results(db, strategy, results):
    for result in results:
        if result["source"] == "scanner":
            db.query(
                "INSERT INTO coins (symbol, source) VALUES (?, 'scanner') "
                "ON CONFLICT (symbol) DO UPDATE SET updated_at = datetime('now')",
                [result["symbol"]],
            )
        details = {
            key: result[key]
            for key in ("methods", "weekly_agrees", "close", "stop_loss", "take_profit")
        }
        db.query(
            "INSERT OR REPLACE INTO signals "
            "(date, symbol, strategy_name, strategy_version, score, signal, details) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                result["date"], result["symbol"], strategy["name"], strategy["version"],
                result["score"], result["signal"], json.dumps(details),
            ],
        )
