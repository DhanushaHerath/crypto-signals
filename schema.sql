CREATE TABLE IF NOT EXISTS coins (
  symbol     TEXT PRIMARY KEY,
  source     TEXT NOT NULL CHECK (source IN ('scanner', 'manual')),
  active     INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS strategies (
  name       TEXT NOT NULL,
  version    INTEGER NOT NULL,
  config     TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (name, version)
);

CREATE TABLE IF NOT EXISTS signals (
  date             TEXT NOT NULL,
  symbol           TEXT NOT NULL,
  strategy_name    TEXT NOT NULL,
  strategy_version INTEGER NOT NULL,
  score            REAL NOT NULL,
  signal           TEXT NOT NULL,
  details          TEXT NOT NULL,
  PRIMARY KEY (date, symbol, strategy_name, strategy_version)
);

CREATE TABLE IF NOT EXISTS paper_trades (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  symbol           TEXT NOT NULL,
  strategy_name    TEXT NOT NULL,
  strategy_version INTEGER NOT NULL,
  signal_date      TEXT NOT NULL,
  score            REAL NOT NULL,
  indicators       TEXT NOT NULL,
  status           TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'open', 'closed')),
  size_usdt        REAL NOT NULL,
  entry_date       TEXT,
  entry_price      REAL,
  stop_loss        REAL,
  take_profit      REAL,
  exit_date        TEXT,
  exit_price       REAL,
  exit_reason      TEXT,
  fees_usdt        REAL,
  pnl_usdt         REAL,
  created_at       TEXT,
  UNIQUE (symbol, strategy_name, strategy_version, signal_date)
);

CREATE TABLE IF NOT EXISTS settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

INSERT OR IGNORE INTO settings (key, value) VALUES ('live_trading_enabled', 'false');
