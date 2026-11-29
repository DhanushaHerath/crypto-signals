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

- Support මත stop-loss, resistance මත take-profit (Phase 3).
- Paper trading (Phase 3), Dashboard (Phase 4), Live (Phase 6).
- Backtest: weights සහ 70 සීමාව තවම ඉතිහාස data මත පරීක්ෂා කර නැත.

> කිසිම ක්‍රමයක් ලාභ සහතික නොකරයි. මෙය ආයෝජන උපදෙස් නොවේ.
