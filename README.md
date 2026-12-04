# TenderHunt

An agent that finds public tenders in Ethiopia that match a company's business, and sends them on Telegram.

**Status: all 5 phases built.** Tenders are collected, the AI judges which fit each company, alerts go out on Telegram
([@tenderhunt_et_bot](https://t.me/tenderhunt_et_bot)), and a web page sets up the profile. Deploying: [docs/deploy.md](docs/deploy.md).

![A company profile with the tenders the AI judged as fitting](docs/screenshot.png)

## How it works

1. **Collect** tenders from public sources on a schedule, without duplicates.
2. **Profile**: each company describes what it sells or does, where it works and what size of contract it wants.
3. **Match**: cheap keyword and category filters first, then the AI (Gemini, free tier) reads only the likely ones
   and explains why each fits.
4. **Alert** on Telegram, with the deadline and a link, plus a simple web page to set up the profile.
5. **Schedule**: a GitHub Actions workflow starts a round every 6 hours (Render's free plan has no scheduled jobs).

## Sources

| Source | Status | How |
|---|---|---|
| World Bank projects in Ethiopia | ✅ working | Official public API, invitations for bids and requests for expressions of interest |
| Ethiopian e-GP (PPA) | ⏳ blocked for now | `production.egp.gov.et`: its HTTPS certificate chain is incomplete, so secure connections fail |
| UNDP, UNGM, AfDB | ⏳ to check | UNDP's `robots.txt` disallows all crawling; UNGM and AfDB block automated access. Looking for official feeds |
| Newspapers and tender boards | ⏳ later | Only where the site's terms allow automated access |

## Web page

`frontend/` (Next.js): a start page to create a profile and browse open tenders, and a profile page with the AI's
matches, **Find matches now**, **Connect Telegram**, edit and delete. There are no accounts: the profile's edit key
lives in the browser and in a private link (`/profile#id=…&key=…`); the part after `#` is never sent to a server.

## Run it

```bash
docker compose up -d db
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # on macOS/Linux: .venv/bin/python
cp .env.example .env                               # add GEMINI_API_KEY and TELEGRAM_BOT_TOKEN
.venv/Scripts/python scripts/fetch_tenders.py      # collect tenders
.venv/Scripts/python scripts/run_matching.py       # judge new candidates for every profile
.venv/Scripts/python scripts/run_bot.py            # the Telegram bot (needs TELEGRAM_BOT_TOKEN)
.venv/Scripts/python scripts/hunt.py               # fetch, match and alert in one go
.venv/Scripts/python -m uvicorn tenderhunt.main:app --port 8010
.venv/Scripts/python -m pytest -q

cd ../frontend
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8010 npm run dev
```

## API

| Endpoint | What it does |
|---|---|
| `GET /health` | Status |
| `GET /tenders?q=&status=open\|all&source=&category=&limit=&offset=` | Tenders, newest first; `open` hides those whose deadline has passed |
| `GET /tenders/{id}` | One tender with its full notice text and contact |
| `GET /profile-options` | The categories and Ethiopian regions a profile can choose |
| `POST /companies` | Create a profile; the answer holds a secret `edit_token`, shown only once |
| `GET /companies/{id}` | A profile |
| `PUT` / `DELETE /companies/{id}` | Change or delete a profile; needs the `X-Edit-Token` header |
| `GET /companies/{id}/candidates` | Open tenders the profile picks out, best first, with the keywords that matched |
| `POST /companies/{id}/match` | Let the AI judge the candidates not judged yet (needs `X-Edit-Token`: it spends AI quota) |
| `GET /companies/{id}/matches?include_rejected=` | The AI's verdicts on open tenders: fits first, then maybes, each with a reason |
| `POST /companies/{id}/telegram-link` | A one-time `t.me` link (valid one hour) that connects a Telegram chat to the profile; needs `X-Edit-Token` |
| `GET /companies/{id}/telegram` | Whether a chat is connected |
| `POST /telegram/webhook` | Updates from Telegram once deployed; checks the `X-Telegram-Bot-Api-Secret-Token` header |

### Telegram bot

Open the profile's **Connect Telegram** link on a phone and press **Start**: that chat now gets each new fit and maybe
once, with the buyer, deadline, the AI's reason and a button to the notice (at most 8 per company per run; the rest
with `/matches`). Commands: `/matches`, `/stop`, `/help`. Only private chats are answered.

Locally the bot runs by long polling (`scripts/run_bot.py`); deployed, Telegram calls the webhook instead.
`scripts/hunt.py` runs a whole round for a schedule: collect tenders, judge new candidates, send alerts.

### How candidates are picked

First, a cheap keyword filter:

- each keyword found in the title counts 3, in the notice text 1; plurals count (`laptop` finds "laptops");
- a tender with an excluded word is dropped;
- if the profile names categories (goods, works, consulting, other services), other categories are dropped;
- if it names regions, the tender must mention one of them; no regions means anywhere in Ethiopia.

Then the AI (Gemini) reads those candidates, up to 8 per request, and judges each against the company's own
description: **fit**, **maybe** (e.g. only one lot fits) or **no** (the keywords matched by accident), with a short
reason written to the company. It catches what keywords cannot, such as a licence grade the company does not hold.
Each tender is judged once per version of a profile; editing the profile has it judged again.
`scripts/run_matching.py` does this for every profile, after `scripts/fetch_tenders.py`.

**Privacy:** Gemini's free tier may use what it is sent to improve Google's products. Tenders are public, but the
profile's name and description are sent too, so a profile should not hold anything confidential.

There are no accounts yet: whoever holds a profile's edit key can change it. Only a hash of the key is stored.

## License

MIT, see [LICENSE](LICENSE).
