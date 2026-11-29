# Crypto Signal & Paper Trading System

Binance හි swing-trade signals සොයන පද්ධතිය. **Phase 1** (data, indicators, scoring) සහ
**Phase 2** (D1, GitHub Actions, Telegram) සඳහා code සාදා ඇත. Phase 2 ක්‍රියාත්මක කිරීමට
[SETUP.md](SETUP.md) බලන්න. සැබෑ trade කිසිවක් සිදු නොවේ, Binance API key එකක් අවශ්‍ය නැත.

## Run කරන විදිය (PowerShell)

පළමු වතාවට පමණක්:

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

දිනපතා scan එක (UTC 00:00 = ලංකාවේ පෙ.ව. 5:30 ට පසු):

```powershell
.\.venv\Scripts\python.exe -m cryptosignals.scan
```

තෝරාගත් coins පමණක්:

```powershell
.\.venv\Scripts\python.exe -m cryptosignals.scan --symbols SOLUSDT BNBUSDT
```

Tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

ප්‍රතිඵල `results/signals_<දිනය>.json` ගොනුවේ save වේ. එහි සෑම method එකකම score සහ indicator අගයන් ඇත.

## Paper trading (Phase 3)

සැබෑ order කිසිවක් Binance වෙත නොයවයි.

- දිනපතා scan එක සෑම BUY signal එකකටම `pending` trade එකක් හදයි (coin එකකට එකවර එකක් පමණි).
- **Entry:** signal candle එකට පසු දවසේ open (00:00 UTC).
- **Stop-loss:** entry − 1.5 × ATR. **Take-profit:** අවදානම මෙන් 2 ගුණයක්.
- **දවස් 7** කින් close නොවුණොත් market මිලට close කරයි.
- ප්‍රමාණය 100 USDT, fee පැත්තකට 0.1%.
- පැයෙන් පැයට (`paper-monitor.yml`) hourly candles බලයි. එකම candle එකේ stop සහ target දෙකම වැදුණොත් **පාඩුවක්** ලෙස ගනී.
- Slippage ගණන් නොගනී, එබැවින් සැබෑ ප්‍රතිඵල මීට වඩා නරක විය හැක.

අතින් run කිරීමට (D1 environment variables අවශ්‍යයි): `python -m cryptosignals.paper`

## වෙනස් කළ හැකි ගොනු

| ගොනුව | කාර්යය |
|---|---|
| `watchlist.json` | හැමවිටම analyse කළ යුතු coins |
| `strategy.json` | method weights, BUY rule, scanner සීමා. වෙනස් කරන විට `version` එක වැඩි කරන්න |

## Score එක ගණනය වන විදිය

- සෑම method එකක්ම -2 සිට +2 දක්වා අගයක් දෙයි.
- Weighted average එක 0-100 අතරට හරවයි (50 = මධ්‍යස්ථ).
- **BUY** = score 70+ **සහ** weekly trend එක එකඟ වීම **සහ** ATR 15% ට වඩා අඩු වීම.
- Volume අනුව ඉහළම coins 100 ගන්නා නමුත් 24h volume 5M USDT ට අඩු ඒවා ඉවත් වේ. එබැවින් analyse වන ගණන 100 ට වඩා අඩු විය හැක.
- `STOP` / `TARGET` දළ අගයන් පමණි (අවසන් close එක මත). සැබෑ paper entry එක Phase 3 හිදී ඊළඟ daily open එකෙන් ගනී.

## Plan එකෙන් වෙනස් කළ දේ

- `pandas-ta` වෙනුවට indicators සාමාන්‍ය pandas වලින් ලිවුවා (අලුත් Python/numpy සමඟ install ගැටලු ඇති නිසා).
- Data ගන්නේ `data-api.binance.vision` වෙතින් (GitHub Actions හි US servers වලින් `api.binance.com` block විය හැක).
- ඉතා අස්ථාවර coins වලට BUY නොදීමේ `max_atr_pct` rule එක එකතු කළා.

## තවම නැති දේ

- Support මත stop-loss, resistance මත take-profit (පසුව වෙනම strategy version එකක් ලෙස සංසන්දනය කිරීමට).
- Dashboard (Phase 4), Live (Phase 6).
- Backtest: weights සහ 70 සීමාව තවම ඉතිහාස data මත පරීක්ෂා කර නැත.

> කිසිම ක්‍රමයක් ලාභ සහතික නොකරයි. මෙය ආයෝජන උපදෙස් නොවේ.

## පැය 2 / 4 / 12 signals

| Timeframe | තහවුරු කරන ඉහළ timeframe | උපරිම තියාගන්නා කාලය | දිනකට trades (default) |
|---|---|---|---|
| 2h | 12h | දවස් 1 | 3 |
| 4h | 1d | දවස් 2 | 3 |
| 12h | 1w | දවස් 5 | 2 |
| 1d | 1w | දවස් 7 | 10 |

- සැකසුම් `timeframes/*.json` ගොනුවල. වෙනස් කළහොත් `version` වැඩි කරන්න.
- දිනකට trades ගණන Dashboard හි **Settings** වලින් වෙනස් කරන්න (0 = off).
- පැයකට වරක් `python -m cryptosignals.cycle` අලුත් candle ඇති timeframes scan කර trades බලයි.
- Intraday trade එකක entry එක signal එක හැදුණාට පසු එන පළමු 15m candle එකෙනි (GitHub ප්‍රමාද විය හැකි නිසා).
- Backtest: `python -m cryptosignals.backtest --strategy timeframes/4h.json --days 365`
