const view = document.getElementById("view");
const PRICE_URL = "https://data-api.binance.vision/api/v3/ticker/price";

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
  const cards = Object.entries(signal.methods).map(([name, m]) => {
    const values = Object.entries(m.values)
      .map(([k, v]) => `${k}: ${typeof v === "number" ? price(v) : v ?? "–"}`)
      .join(", ");
    return el("div", { className: "method" },
      el("b", { textContent: `${name} ` }),
      el("span", { className: tone(m.score), textContent: m.score > 0 ? `+${m.score}` : m.score }),
      el("div", { className: "muted", textContent: values }));
  });
  return el("tr", { className: "detail", hidden: true },
    el("td", { colSpan: 7 }, el("div", { className: "methods" }, ...cards)));
}

function signalRows(signals) {
  return signals.flatMap((s) => {
    const detail = methodDetails(s);
    const toggle = el("button", { textContent: "විස්තර", ariaExpanded: "false" });
    toggle.onclick = () => {
      detail.hidden = !detail.hidden;
      toggle.ariaExpanded = String(!detail.hidden);
    };
    const row = el("tr", {},
      cell(s.symbol),
      cell(s.score.toFixed(1)),
      cell(s.signal === "BUY" ? "BUY" : "–", s.signal === "BUY" ? "good" : "muted"),
      cell(s.weekly_agrees ? "ඔව්" : "නැහැ"),
      cell(price(s.close)),
      cell(`${price(s.stop_loss)} / ${price(s.take_profit)}`),
      el("td", {}, toggle));
    return [row, detail];
  });
}

async function todayPage() {
  const data = await api("today");
  if (!data.date) return [empty("තවම scan data නැහැ.")];
  const headings = ["Coin", "Score", "Signal", "Weekly", "Close", "Stop / Target", ""];
  const watched = data.signals.filter((s) => data.watchlist.includes(s.symbol));
  return [
    empty(`${data.date} daily candle · ${data.strategy} · coins ${data.signals.length}`),
    el("h2", { textContent: "ඉහළම 10" }),
    table(headings, signalRows(data.signals.slice(0, 10))),
    el("h2", { textContent: "Watchlist" }),
    watched.length ? table(headings, signalRows(watched)) : empty("Watchlist data නැහැ."),
  ];
}

async function openPage() {
  const { trades } = await api("open");
  if (!trades.length) return [empty("Open trades නැහැ.")];
  const prices = await currentPrices(trades.map((t) => t.symbol));
  const rows = trades.map((t) => {
    if (t.status === "pending") {
      return el("tr", {}, cell(t.symbol),
        el("td", { colSpan: 6, className: "muted", textContent: `pending (signal ${t.signal_date})` }));
    }
    const now = prices[t.symbol];
    // Includes both fees, as if closed at the current price (fee rate 0.1%).
    const quantity = t.size_usdt / t.entry_price;
    const pnl = now == null ? null
      : quantity * (now - t.entry_price) - 0.001 * (t.size_usdt + quantity * now);
    return el("tr", {},
      cell(t.symbol),
      cell(price(t.entry_price)),
      cell(price(now)),
      cell(money(pnl), tone(pnl)),
      cell(now == null ? "–" : `${price(t.stop_loss)} (${percent((100 * (t.stop_loss - now)) / now)})`),
      cell(now == null ? "–" : `${price(t.take_profit)} (${percent((100 * (t.take_profit - now)) / now)})`),
      cell(`${t.entry_date} UTC`));
  });
  return [
    table(["Coin", "Entry", "දැන්", "P/L USDT", "Stop (දුර)", "Target (දුර)", "Opened"], rows),
    empty("මිල page එක load වන විට Binance වෙතින් ගනී."),
  ];
}

async function historyPage() {
  const { stats, trades } = await api("history");
  if (!trades.length) return [empty("තවම close වූ trades නැහැ.")];
  const summary = stats.map((s) => el("tr", {},
    cell(s.strategy),
    cell(s.closed),
    cell(`${s.wins} / ${s.losses}`),
    cell(`${s.win_rate.toFixed(0)}%`),
    cell(money(s.net), tone(s.net)),
    cell(money(s.average_win)),
    cell(money(s.average_loss)),
    cell(s.max_drawdown.toFixed(2))));
  const rows = trades.map((t) => el("tr", {},
    cell(t.symbol),
    cell(`v${t.strategy_version}`),
    cell(price(t.entry_price)),
    cell(price(t.exit_price)),
    cell(t.exit_reason),
    cell(money(t.pnl_usdt), tone(t.pnl_usdt)),
    cell(`${t.exit_date} UTC`)));
  const total = trades.length;
  return [
    total < 20 ? empty(`Trades ${total}/20. 20 ට අඩු නිසා මේ සංඛ්‍යා මත තීරණ නොගන්න.`) : null,
    table(["Strategy", "Trades", "Win / Loss", "Win rate", "Net", "Avg win", "Avg loss", "Max drawdown"], summary),
    el("h2", { textContent: "Trades" }),
    table(["Coin", "Version", "Entry", "Exit", "හේතුව", "P/L USDT", "Closed"], rows),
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

  const form = el("form", {}, input, el("button", { textContent: "එකතු කරන්න" }));
  form.onsubmit = async (event) => {
    event.preventDefault();
    const symbol = input.value.trim().toUpperCase();
    // Ask Binance first so that a typing mistake is not saved.
    if (!(symbol in (await currentPrices([symbol])))) {
      message.textContent = `${symbol} Binance හි හමු වුණේ නැහැ.`;
      return;
    }
    await change("add", symbol);
  };

  const rows = coins.map(({ symbol }) => {
    const button = el("button", { textContent: "ඉවත් කරන්න" });
    button.onclick = () => change("remove", symbol);
    return el("tr", {}, cell(symbol), el("td", {}, button));
  });
  return [
    form,
    message,
    coins.length ? table(["Coin", ""], rows) : empty("Watchlist හිස්."),
    empty("වෙනස්කම් ඊළඟ daily scan එකේ සිට බලපායි."),
  ];
}

const pages = { today: todayPage, open: openPage, history: historyPage, watchlist: watchlistPage };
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
    content = [el("p", { className: "bad", textContent: `Load කළ නොහැකි විය: ${error.message}` })];
  }
  // Ignore a slow page if the user has already moved to another one.
  if (request === latest) view.replaceChildren(...content.filter(Boolean));
}

addEventListener("hashchange", render);
render();
api("today")
  .then((d) => { document.getElementById("live").textContent = d.live_trading_enabled ? "ON" : "OFF"; })
  .catch(() => {});
