import assert from "node:assert/strict";
import { test } from "node:test";
import { byStrategy, summarise } from "../lib/stats.js";

const trade = (id, pnl, version = 2) => ({
  id,
  pnl_usdt: pnl,
  exit_date: `2026-01-${String(id).padStart(2, "0")} 00:00`,
  strategy_name: "s",
  strategy_version: version,
});

test("totals and drawdown follow exit order", () => {
  const result = summarise([trade(3, -4), trade(1, 10), trade(2, -3), trade(4, 5)]);
  assert.equal(result.closed, 4);
  assert.equal(result.wins, 2);
  assert.equal(result.win_rate, 50);
  assert.equal(result.net, 8);
  assert.equal(result.average_win, 7.5);
  assert.equal(result.average_loss, -3.5);
  assert.equal(result.max_drawdown, 7); // from +10 down to +3
});

test("no trades", () => {
  const result = summarise([]);
  assert.equal(result.win_rate, null);
  assert.equal(result.max_drawdown, 0);
});

test("versions are kept apart", () => {
  const rows = byStrategy([trade(1, 1, 2), trade(2, -1, 3)]);
  assert.deepEqual(rows.map((r) => [r.strategy, r.net]), [["s v2", 1], ["s v3", -1]]);
});
