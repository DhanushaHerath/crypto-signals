// Statistics for closed paper trades, grouped by strategy version.

const sum = (values) => values.reduce((total, v) => total + v, 0);
const average = (values) => (values.length ? sum(values) / values.length : null);

export function summarise(trades) {
  const ordered = [...trades].sort((a, b) => a.exit_date.localeCompare(b.exit_date) || a.id - b.id);
  const results = ordered.map((t) => t.pnl_usdt);
  const wins = results.filter((v) => v > 0);
  const losses = results.filter((v) => v <= 0);

  // Largest fall of the running total from its highest point so far.
  let total = 0;
  let peak = 0;
  let drawdown = 0;
  for (const value of results) {
    total += value;
    peak = Math.max(peak, total);
    drawdown = Math.max(drawdown, peak - total);
  }

  return {
    closed: results.length,
    wins: wins.length,
    losses: losses.length,
    win_rate: results.length ? (100 * wins.length) / results.length : null,
    net: total,
    average_win: average(wins),
    average_loss: average(losses),
    max_drawdown: drawdown,
  };
}

export function byStrategy(trades) {
  const groups = new Map();
  for (const trade of trades) {
    const key = `${trade.strategy_name} v${trade.strategy_version}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(trade);
  }
  return [...groups].map(([strategy, list]) => ({ strategy, ...summarise(list) }));
}
