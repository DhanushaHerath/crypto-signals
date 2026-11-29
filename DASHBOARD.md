# Dashboard (Phase 4)

Cloudflare Pages + Pages Functions. D1 database `crypto-signals` එක කියවයි.
මුළු site එකම password එකකින් ආරක්ෂා කර ඇත. Password නැතිනම් කිසිවක් නොපෙන්වයි.

## Deploy (PowerShell, `dashboard` folder එකේ සිට)

Live URL: https://crypto-signals-dashboard-cn8.pages.dev

Project එක හැදීම (එක් වරක්):

```powershell
wrangler.cmd pages project create crypto-signals-dashboard --production-branch main
```

Password දැමීම (අවම අකුරු 12; වෙන තැනක භාවිතා නොකරන දිග password එකක්):

```powershell
wrangler.cmd pages secret put DASHBOARD_PASSWORD --project-name crypto-signals-dashboard
```

Deploy:

```powershell
wrangler.cmd pages deploy --branch main
```

Password වෙනස් කළහොත් නැවත deploy කළ යුතුය. Login කවුළුවේ user name එකට ඕනෑම දෙයක් දිය හැක.

## දැනගත යුතු දේ

- වැරදි password උත්සාහ ගණන සීමා නොකෙරේ. එබැවින් දිග, අනුමාන කළ නොහැකි password එකක් දමන්න.
- Open trades වල දැන් මිල browser එකෙන් Binance වෙතින් ගනී. P/L එක 0.1% fee දෙකම අඩු කළ අගයකි.
- Live auto-trade switch එකක් නැත (Phase 6).

## Tests

```powershell
node --test
```
