# Phase 2 setup (Telegram + Cloudflare + GitHub)

D1 database එක (`crypto-signals`) සහ tables දැනටමත් හදා ඇත.
පහත keys **chat එකට හෝ code එකට දාන්න එපා**. GitHub secrets වලට පමණක් දාන්න.

## 1. Telegram bot

1. Telegram එකේ `@BotFather` විවෘත කර `/newbot` යවන්න. නමක් සහ `bot` වලින් අවසන් වන username එකක් දෙන්න.
2. ලැබෙන **token** එක තබාගන්න.
3. ඔබේ අලුත් bot විවෘත කර **Start** ඔබා ඕනෑම message එකක් යවන්න.
4. Browser එකේ `https://api.telegram.org/bot<TOKEN>/getUpdates` විවෘත කරන්න.
   `"chat":{"id":123456789` හි අංකය **chat id** එකයි.

## 2. Cloudflare

1. **Account ID:** dash.cloudflare.com → Workers & Pages → දකුණු පැත්තේ "Account ID".
2. **API token:** My Profile → API Tokens → Create Token → Create Custom Token.
   - Permissions: `Account` → `D1` → `Edit` (වෙන කිසිවක් එපා)
   - Account Resources: ඔබේ account එක පමණක්

## 3. GitHub secrets

Repository එක → Settings → Secrets and variables → Actions → New repository secret.

| නම | අගය |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID` | Account ID |
| `CLOUDFLARE_API_TOKEN` | D1 API token |
| `D1_DATABASE_ID` | `a869ade2-a437-4433-8bff-ee0f42523af9` |
| `TELEGRAM_BOT_TOKEN` | BotFather token |
| `TELEGRAM_CHAT_ID` | chat id |

## 4. පරීක්ෂා කිරීම

Repository එක → Actions → **Daily scan** → **Run workflow**.
විනාඩි කිහිපයකින් Telegram message එකක් ලැබිය යුතුය. අසාර්ථක වුවහොත් "Daily scan FAILED" message එකක් එයි.

## දැනගත යුතු දේ

- Scan එක දිනපතා 00:15 UTC (ලංකාවේ පෙ.ව. 5:45) ට schedule කර ඇත. GitHub cron ප්‍රමාද විය හැක.
- `strategy.json` වෙනස් කළහොත් `version` එක වැඩි කරන්න; නැතිනම් scan එක අසාර්ථක වේ.
- `watchlist.json` වලට දාන coin database එකට එකතු වේ. File එකෙන් ඉවත් කළාට database එකෙන් ඉවත් නොවේ
  (Dashboard එක එන තුරු D1 console එකේ `active = 0` කරන්න).
