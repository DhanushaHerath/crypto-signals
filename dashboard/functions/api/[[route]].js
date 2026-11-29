import { byStrategy } from "../../lib/stats.js";
import { DEFAULT_LIMITS, STRATEGIES, isTimeframe, validLimit } from "../../lib/timeframes.js";

const SYMBOL = /^[A-Z0-9]{2,20}USDT$/;
const json = (data, status = 200) => Response.json(data, { status });
const all = async (db, sql, ...params) => (await db.prepare(sql).bind(...params).all()).results;

async function today(db, timeframe) {
  // This timeframe's newest scan, and the newest strategy version that ran it.
  const rows = await all(
    db,
    `SELECT * FROM signals
      WHERE strategy_name = ?1
        AND date = (SELECT max(date) FROM signals WHERE strategy_name = ?1)
        AND strategy_version = (SELECT max(strategy_version) FROM signals
              WHERE strategy_name = ?1
                AND date = (SELECT max(date) FROM signals WHERE strategy_name = ?1))
      ORDER BY score DESC`,
    STRATEGIES[timeframe],
  );
  const manual = await all(db, "SELECT symbol FROM coins WHERE source = 'manual' AND active = 1");
  const live = await all(db, "SELECT value FROM settings WHERE key = 'live_trading_enabled'");
  return json({
    date: rows[0]?.date ?? null,
    strategy: rows[0] ? `${rows[0].strategy_name} v${rows[0].strategy_version}` : null,
    watchlist: manual.map((r) => r.symbol),
    live_trading_enabled: live[0]?.value === "true",
    signals: rows.map((r) => ({
      symbol: r.symbol,
      score: r.score,
      signal: r.signal,
      ...JSON.parse(r.details),
    })),
  });
}

const TRADE_COLUMNS = `id, symbol, strategy_name, strategy_version, signal_date, score, status,
  size_usdt, entry_date, entry_price, stop_loss, take_profit, exit_date, exit_price,
  exit_reason, fees_usdt, pnl_usdt`;

async function openTrades(db) {
  return json({
    trades: await all(
      db,
      `SELECT ${TRADE_COLUMNS} FROM paper_trades WHERE status != 'closed' ORDER BY id DESC`,
    ),
  });
}

async function history(db) {
  const trades = await all(
    db,
    `SELECT ${TRADE_COLUMNS} FROM paper_trades WHERE status = 'closed'
      ORDER BY exit_date DESC, id DESC`,
  );
  return json({ stats: byStrategy(trades), trades });
}

async function settings(db) {
  const saved = await all(db, "SELECT key, value FROM settings WHERE key LIKE 'max_trades_%'");
  const made = await all(
    db,
    `SELECT strategy_name, count(*) AS n FROM paper_trades
      WHERE substr(created_at, 1, 10) = date('now') GROUP BY strategy_name`,
  );
  return json({
    timeframes: Object.entries(STRATEGIES).map(([timeframe, strategy]) => {
      const row = saved.find((r) => r.key === `max_trades_${timeframe}`);
      return {
        timeframe,
        limit: row ? Number(row.value) : DEFAULT_LIMITS[timeframe],
        today: made.find((r) => r.strategy_name === strategy)?.n ?? 0,
      };
    }),
  });
}

// Only the trade limits can be changed here, never any other setting.
async function changeSettings(db, request) {
  let body;
  try {
    body = await request.json();
  } catch {
    return json({ error: "invalid request" }, 400);
  }
  if (!isTimeframe(body?.timeframe) || !validLimit(body?.limit)) {
    return json({ error: "limit must be a whole number from 0 to 20" }, 400);
  }
  await db
    .prepare(
      `INSERT INTO settings (key, value) VALUES (?, ?)
       ON CONFLICT (key) DO UPDATE SET value = excluded.value`,
    )
    .bind(`max_trades_${body.timeframe}`, String(body.limit))
    .run();
  return settings(db);
}

async function watchlist(db) {
  return json({
    coins: await all(
      db,
      "SELECT symbol FROM coins WHERE source = 'manual' AND active = 1 ORDER BY symbol",
    ),
  });
}

async function changeWatchlist(db, request) {
  let body;
  try {
    body = await request.json();
  } catch {
    return json({ error: "invalid request" }, 400);
  }
  const symbol = String(body?.symbol ?? "").toUpperCase();
  if (!SYMBOL.test(symbol)) return json({ error: "symbol must look like SOLUSDT" }, 400);

  if (body.action === "add") {
    await db
      .prepare(
        `INSERT INTO coins (symbol, source, active) VALUES (?, 'manual', 1)
         ON CONFLICT (symbol) DO UPDATE SET source = 'manual', active = 1,
           updated_at = datetime('now')`,
      )
      .bind(symbol)
      .run();
  } else if (body.action === "remove") {
    // Kept as inactive so that watchlist.json does not add it back.
    await db
      .prepare("UPDATE coins SET active = 0, updated_at = datetime('now') WHERE symbol = ?")
      .bind(symbol)
      .run();
  } else {
    return json({ error: "action must be add or remove" }, 400);
  }
  return watchlist(db);
}

export async function onRequest({ request, env, params }) {
  const route = (params.route ?? []).join("/");
  const method = request.method;
  if (method === "GET" && route === "today") {
    const timeframe = new URL(request.url).searchParams.get("tf") ?? "1d";
    if (!isTimeframe(timeframe)) return json({ error: "unknown timeframe" }, 400);
    return today(env.DB, timeframe);
  }
  if (method === "GET" && route === "settings") return settings(env.DB);
  if (method === "POST" && route === "settings") return changeSettings(env.DB, request);
  if (method === "GET" && route === "open") return openTrades(env.DB);
  if (method === "GET" && route === "history") return history(env.DB);
  if (method === "GET" && route === "watchlist") return watchlist(env.DB);
  if (method === "POST" && route === "watchlist") return changeWatchlist(env.DB, request);
  return json({ error: "not found" }, 404);
}
