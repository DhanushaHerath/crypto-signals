import { byStrategy } from "../../lib/stats.js";

const SYMBOL = /^[A-Z0-9]{2,20}USDT$/;
const json = (data, status = 200) => Response.json(data, { status });
const all = async (db, sql, ...params) => (await db.prepare(sql).bind(...params).all()).results;

async function today(db) {
  // Newest scan date, and the newest strategy version that scanned on it.
  const rows = await all(
    db,
    `SELECT * FROM signals
      WHERE date = (SELECT max(date) FROM signals)
        AND strategy_version =
            (SELECT max(strategy_version) FROM signals WHERE date = (SELECT max(date) FROM signals))
      ORDER BY score DESC`,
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
  if (method === "GET" && route === "today") return today(env.DB);
  if (method === "GET" && route === "open") return openTrades(env.DB);
  if (method === "GET" && route === "history") return history(env.DB);
  if (method === "GET" && route === "watchlist") return watchlist(env.DB);
  if (method === "POST" && route === "watchlist") return changeWatchlist(env.DB, request);
  return json({ error: "not found" }, 404);
}
