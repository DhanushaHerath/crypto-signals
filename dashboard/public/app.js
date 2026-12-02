const view = document.getElementById("view");
const PRICE_URL = "https://data-api.binance.vision/api/v3/ticker/price";
const TIMEFRAMES = ["2h", "4h", "12h", "1d"];
const timeframeOf = (strategy) => strategy.match(/^intraday-(\w+)/)?.[1] ?? "1d";
const label = (timeframe) => timeframe.toUpperCase();
let selected = "1d";

// All text goes through textContent, so data is never read as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

const price = (v) => (v == null ? "–" : Number(v.toPrecision(6)).toString());
const money = (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(2)}`);
const percent = (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(1)}%`);
const tone = (v) => (v > 0 ? "good" : v < 0 ? "bad" : "");
const cell = (text, className = "") => el("td", { textContent: text, className });

// "SOLUSDT" shown as SOL with a smaller /USDT.
const coin = (symbol) => el("td", { className: "coin" },
  symbol.replace(/USDT$/, ""), el("em", { textContent: " /USDT" }));

// Paper trades only ever buy first (long); selling is how they close.
const side = (name) => el("span", {
  className: `side ${name === "BUY" ? "buy" : name === "SELL" ? "sell" : "none"}`,
  textContent: name,
});

const cards = (items) => el("div", { className: "cards" },
  ...items.map(([label, value, className = ""]) => el("div", { className: "stat" },
    el("small", { textContent: label }), el("strong", { textContent: value, className }))));

function scoreCell(score) {
  const fill = el("i", { className: score >= 70 ? "high" : score >= 45 ? "mid" : "low" });
  fill.style.width = `${score}%`;
  return el("td", {}, el("span", { className: "score" },
    el("span", { className: "bar" }, fill), score.toFixed(1)));
}

function table(headings, rows) {
  const head = el("tr", {}, ...headings.map((h) => el("th", { textContent: h })));
  return el("div", { className: "scroll" },
    el("table", {}, el("thead", {}, head), el("tbody", {}, ...rows)));
}

const empty = (text) => el("p", { className: "muted", textContent: text });

async function api(path, options) {
  const response = await fetch(`/api/${path}`, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `error ${response.status}`);
  return data;
}

async function currentPrices(symbols) {
  if (!symbols.length) return {};
  try {
    const query = encodeURIComponent(JSON.stringify([...new Set(symbols)]));
    const response = await fetch(`${PRICE_URL}?symbols=${query}`, { credentials: "omit" });
    if (!response.ok) return {};
    return Object.fromEntries((await response.json()).map((r) => [r.symbol, Number(r.price)]));
  } catch {
    return {};
  }
}

function methodDetails(signal) {
  const boxes = Object.entries(signal.methods).map(([name, m]) => {
    const values = Object.entries(m.values)
      .map(([k, v]) => `${k}: ${typeof v === "number" ? price(v) : v ?? "–"}`)
      .join(", ");
    return el("div", { className: "method" },
      el("b", { textContent: `${name === "weekly_trend" && selected !== "1d" ? "higher_tf_trend" : name} ` }),
      el("span", { className: tone(m.score), textContent: m.score > 0 ? `+${m.score}` : m.score }),
      el("div", { className: "muted", textContent: values }));
  });
  return el("tr", { className: "detail", hidden: true },
    el("td", { colSpan: 7 }, el("div", { className: "methods" }, ...boxes)));
}

function signalRows(signals) {
  return signals.flatMap((s) => {
    const detail = methodDetails(s);
    const toggle = el("button", { textContent: "Details", ariaExpanded: "false" });
    toggle.onclick = () => {
      detail.hidden = !detail.hidden;
      toggle.ariaExpanded = String(!detail.hidden);
    };
    const row = el("tr", {},
      coin(s.symbol),
      scoreCell(s.score),
      el("td", {}, side(s.signal === "BUY" ? "BUY" : "–")),
      cell(s.weekly_agrees ? "Yes" : "No"),
      cell(price(s.close)),
      cell(`${price(s.stop_loss)} / ${price(s.take_profit)}`),
      el("td", {}, toggle));
    return [row, detail];
  });
}

async function todayPage() {
  const data = await api(`today?tf=${selected}`);
  const tabs = el("div", { className: "tabs" }, ...TIMEFRAMES.map((timeframe) => {
    const tab = el("button", {
      type: "button",
      textContent: label(timeframe),
      className: timeframe === selected ? "primary" : "",
      ariaPressed: String(timeframe === selected),
    });
    tab.onclick = () => {
      selected = timeframe;
      render();
    };
    return tab;
  }));
  if (!data.date) return [tabs, empty(`No ${label(selected)} scan data yet.`)];
  const headings = ["Coin", "Score", "Signal", "Higher TF", "Close", "Stop / Target", ""];
  const watched = data.signals.filter((s) => data.watchlist.includes(s.symbol));
  const buys = data.signals.filter((s) => s.signal === "BUY").length;
  return [
    tabs,
    cards([
      ["Coins scanned", data.signals.length],
      ["BUY signals", buys, buys ? "good" : ""],
      ["Top score", data.signals[0].score.toFixed(1)],
      [`${label(selected)} candle (UTC)`, data.date],
    ]),
    empty(`Strategy: ${data.strategy}`),
    el("h2", { textContent: "Top 10" }),
    table(headings, signalRows(data.signals.slice(0, 10))),
    el("h2", { textContent: "Watchlist" }),
    watched.length ? table(headings, signalRows(watched)) : empty("No watchlist data."),
  ];
}

async function openPage() {
  const { trades } = await api("open");
  if (!trades.length) return [empty("No open trades.")];
  const prices = await currentPrices(trades.map((t) => t.symbol));
  let total = 0;
  let priced = 0;
  const rows = trades.map((t) => {
    if (t.status === "pending") {
      return el("tr", {}, coin(t.symbol), cell(label(timeframeOf(t.strategy_name))), el("td", {}, side("BUY")),
        el("td", { colSpan: 6, className: "muted", textContent: `Waiting for entry (signal ${t.signal_date})` }));
    }
    const now = prices[t.symbol];
    // Includes both fees, as if closed at the current price (fee rate 0.1%).
    const quantity = t.size_usdt / t.entry_price;
    const pnl = now == null ? null
      : quantity * (now - t.entry_price) - 0.001 * (t.size_usdt + quantity * now);
    if (pnl != null) {
      total += pnl;
      priced += 1;
    }
    return el("tr", {},
      coin(t.symbol),
      cell(label(timeframeOf(t.strategy_name))),
      el("td", {}, side("BUY")),
      cell(price(t.entry_price)),
      cell(price(now)),
      cell(money(pnl), tone(pnl)),
      cell(now == null ? price(t.stop_loss) : `${price(t.stop_loss)} (${percent((100 * (t.stop_loss - now)) / now)})`, "bad"),
      cell(now == null ? price(t.take_profit) : `${price(t.take_profit)} (${percent((100 * (t.take_profit - now)) / now)})`, "good"),
      cell(`${t.entry_date} UTC`));
  });
  const running = trades.filter((t) => t.status === "open");
  return [
    cards([
      ["Open trades", running.length],
      ["Waiting", trades.length - running.length],
      ["Invested (virtual)", `${running.reduce((sum, t) => sum + t.size_usdt, 0)} USDT`],
      ["Unrealised P/L", priced ? `${money(total)} USDT` : "–", priced ? tone(total) : ""],
    ]),
    table(["Coin", "TF", "Side", "Entry", "Now", "P/L USDT", "Stop (distance)", "Target (distance)", "Opened"], rows),
    empty("All trades are BUY (long) paper trades. Prices are read from Binance when the page loads."),
  ];
}

async function historyPage() {
  const { stats, trades } = await api("history");
  if (!trades.length) return [empty("No closed trades yet.")];
  const summary = stats.map((s) => el("tr", {},
    cell(`${label(timeframeOf(s.strategy))} · v${s.strategy.split(" v")[1]}`),
    cell(s.closed),
    cell(`${s.wins} / ${s.losses}`),
    cell(`${s.win_rate.toFixed(0)}%`),
    cell(money(s.net), tone(s.net)),
    cell(money(s.average_win)),
    cell(money(s.average_loss)),
    cell(s.max_drawdown.toFixed(2))));
  const rows = trades.map((t) => el("tr", {},
    coin(t.symbol),
    cell(label(timeframeOf(t.strategy_name))),
    el("td", {}, side("BUY")),
    cell(`v${t.strategy_version}`),
    cell(price(t.entry_price)),
    cell(price(t.exit_price)),
    cell(t.exit_reason),
    cell(money(t.pnl_usdt), tone(t.pnl_usdt)),
    cell(`${t.exit_date} UTC`)));
  const total = trades.length;
  const net = trades.reduce((sum, t) => sum + t.pnl_usdt, 0);
  const wins = trades.filter((t) => t.pnl_usdt > 0).length;
  return [
    cards([
      ["Net P/L", `${money(net)} USDT`, tone(net)],
      ["Accuracy (win rate)", `${((100 * wins) / total).toFixed(0)}%`],
      ["Wins", wins, "good"],
      ["Losses", total - wins, "bad"],
    ]),
    total < 20 ? el("p", { className: "notice", textContent: `${total}/20 trades. Too few to base decisions on these numbers.` }) : null,
    table(["Timeframe", "Trades", "Win / Loss", "Accuracy", "Net", "Avg win", "Avg loss", "Max drawdown"], summary),
    el("h2", { textContent: "Trades" }),
    table(["Coin", "TF", "Side", "Version", "Entry", "Exit", "Reason", "P/L USDT", "Closed"], rows),
  ];
}

async function watchlistPage() {
  const { coins } = await api("watchlist");
  const input = el("input", { placeholder: "SOLUSDT", required: true, ariaLabel: "Coin symbol" });
  const message = el("p", { className: "bad", role: "status" });

  async function change(action, symbol) {
    try {
      await api("watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, symbol }),
      });
      await render();
    } catch (error) {
      message.textContent = error.message;
    }
  }

  const form = el("form", {}, input, el("button", { textContent: "Add", className: "primary" }));
  form.onsubmit = async (event) => {
    event.preventDefault();
    const symbol = input.value.trim().toUpperCase();
    // Ask Binance first so that a typing mistake is not saved.
    if (!(symbol in (await currentPrices([symbol])))) {
      message.textContent = `${symbol} was not found on Binance.`;
      return;
    }
    await change("add", symbol);
  };

  const rows = coins.map(({ symbol }) => {
    const button = el("button", { textContent: "Remove" });
    button.onclick = () => change("remove", symbol);
    return el("tr", {}, coin(symbol), el("td", {}, button));
  });
  return [
    form,
    message,
    coins.length ? table(["Coin", ""], rows) : empty("Watchlist is empty."),
    empty("Changes apply from the next daily scan."),
  ];
}

async function settingsPage() {
  const { timeframes } = await api("settings");
  const message = el("p", { role: "status" });
  const rows = timeframes.map((t) => {
    const input = el("input", {
      type: "number", min: 0, max: 20, step: 1, value: t.limit,
      ariaLabel: `Most ${label(t.timeframe)} trades per day`,
    });
    const save = el("button", { type: "button", textContent: "Save", className: "primary" });
    save.onclick = async () => {
      try {
        await api("settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ timeframe: t.timeframe, limit: Number(input.value || NaN) }),
        });
        message.className = "good";
        message.textContent = `${label(t.timeframe)} saved.`;
      } catch (error) {
        message.className = "bad";
        message.textContent = error.message;
      }
    };
    return el("tr", {}, el("td", { className: "coin", textContent: label(t.timeframe) }),
      el("td", {}, input), cell(t.today), el("td", {}, save));
  });
  return [
    el("h2", { textContent: "Paper trades per day" }),
    table(["Timeframe", "Maximum per day", "Opened today", ""], rows),
    message,
    empty("The best scores are taken first. 0 turns a timeframe off. A day starts at 00:00 UTC (5:30 AM Sri Lanka)."),
  ];
}

const pages = {
  today: todayPage, open: openPage, history: historyPage,
  watchlist: watchlistPage, settings: settingsPage,
};
let latest = 0;

async function render() {
  const name = location.hash.slice(1) in pages ? location.hash.slice(1) : "today";
  for (const link of document.querySelectorAll("nav a")) {
    link.classList.toggle("active", link.hash === `#${name}`);
  }
  const request = ++latest;
  view.replaceChildren(empty("Loading…"));
  let content;
  try {
    content = await pages[name]();
  } catch (error) {
    content = [el("p", { className: "bad", textContent: `Could not load: ${error.message}` })];
  }
  // Ignore a slow page if the user has already moved to another one.
  if (request === latest) view.replaceChildren(...content.filter(Boolean));
}

addEventListener("hashchange", render);
render();
api("today")
  .then((d) => { document.getElementById("live").textContent = d.live_trading_enabled ? "ON" : "OFF"; })
  .catch(() => {});

document.getElementById("logout").onclick = async () => {
  await fetch("/api/logout", { method: "POST" });
  location.replace("/login");
};
