# Setup (technical)

For the non-developer walkthrough, see `DEPLOYMENT_GUIDE.md`. This document covers the technical details: environment variables, source dependencies, model lifecycle, and local development.

## Environment variables

Required:
- `ANTHROPIC_API_KEY` — for Haiku (Layer 1, Layer 2) + Sonnet (Layer 3)
- `GMAIL_ADDRESS` — sending Gmail address
- `GMAIL_APP_PASSWORD` — 16-char app password from <https://myaccount.google.com/apppasswords>
- `EMAIL_RECIPIENT` — receiving email address

v3 new sources (all free tier, all recommended):
- `FINNHUB_API_KEY` — US analyst rating actions for MU + semi peers + hyperscalers
- `ALPHA_VANTAGE_KEY` — EPS cross-check
- `DART_API_KEY` — Korean Financial Supervisory Service disclosures (SK Hynix + Samsung)

Optional v3 (Samsung Securities Global research distribution):
- `SAMSUNG_GMAIL_USER` — dedicated Gmail for Samsung Securities PDF distribution
- `SAMSUNG_GMAIL_APP_PW` — Gmail app password for IMAP poll

v3.33 — Yahoo Finance transcript fallback (recommended; without it, SK Hynix + Samsung have no full-transcript source):
- `RESIDENTIAL_PROXY_URL` — Bright Data residential proxy URL for Yahoo Finance scraping. Yahoo blocks GitHub Actions / datacenter IPs with 404; the residential proxy bypasses this. Format: `http://USER-country-us:PASS@brd.superproxy.io:33335` (`-country-us` is a Bright Data routing flag, keep it as-is). The transcript scraper appends a per-request `-session-{N}` token for IP rotation. Bright Data individual accounts work on "Immediate Access" mode (no business KYC required). $4/GB residential after trial credits; expected ~$0.30-1.00/month at our usage. If unset, Motley Fool + IR scrapers still run; Yahoo fallback degrades to `nothing` gracefully.

Model overrides — leave empty in normal operation:
- `HAIKU_MODEL_OVERRIDE` — pin to specific Haiku version
- `SONNET_MODEL_OVERRIDE` — pin to specific Sonnet version

## Workflow schedule

Two GitHub Actions cron jobs:

| Workflow | Schedule (UTC) | What it does |
|---|---|---|
| `deep_tier.yml` | `0 8 * * *` (08:00 daily) | Sequential transcript cascade: Motley Fool (per-ticker pages) → IR-site scrapers → Yahoo Finance via residential proxy (only for names missing full transcript) → Korean broker PDFs → Layer 1 digests |
| `fast_tier.yml` | `0 11`, `30 11`, `5 12 * * 1-5` (weekdays) | Fast fetch → Layer 2 → Layer 3 → email |

Fast tier has 3 cron triggers for redundancy. Idempotency via `state/brief_sent_dates.json` — only the first successful run produces output.

Deep tier `permissions: contents: write` so it can commit `state/digests/` and `state/cache/` back to the repo. Fast tier same for `state/brief_sent_dates.json` + `state/prior_state.json` + `state/eps_revisions_running.json`.

## Weekly report

`weekly.yml` runs one report a week in place of the daily one. Since 28 December 2026 it runs as a trial next to the daily one: with TRIAL in the subject, and only to the mailbox it is sent from. The trial writes only to `state/weekly/`, so the daily brief never notices it, and it ends by itself with the report of the date `LAST_TRIAL` in `src/weekly/start.py`. Two repository variables decide more (Settings → Secrets and variables → Actions → Variables).

| Variable | Value | Effect |
|---|---|---|
| `REPORT_CADENCE` | `weekly` | The weekly report comes, the daily jobs stop. `daily`, or no variable, means daily. |
| `WEEKLY_TRIAL` | `off` | Ends the trial at once. |

**When.** The first start after Friday 22:00 UTC builds the report. GitHub starts scheduled jobs hours late, so the workflow has 24 timers, one for each hour of the day. Most starts find nothing to do and stop within seconds. One timer for all hours would not do: GitHub keeps only one start of a timer waiting, so in a test it began twice in 13 hours. If something fails, the later ones try again until Monday night. If prices or news searches are not available yet, the report waits for them until Saturday noon UTC and then goes out with the gap named. If a week is missed, the next report covers two weeks and says so.

**By hand.** Actions → Weekly report → Run workflow:
- `preview` builds the last finished week and attaches the page to the run. Nothing is sent. It costs about as much as a real report.
- `send` emails the report, also a second time. If the report is saved already, that costs nothing.

**Back to daily.** Set `REPORT_CADENCE` to `daily`. Every weekly report leaves its statuses, tape alarm, cycle phase and relative-strength count in the files the daily brief starts from (`src/weekly/handover.py`), so the daily brief carries on from the last weekly report. The weekly report has no bear, base and bull case and no signal on the US listing; the first daily brief writes its cases anew, and the listing signal stays as the last daily brief left it. The best moment is right after a weekly report, because the daily brief looks back only 36 hours for news.

**Cost limits.** $1 per run, $2 for all tries at one report. Every try leaves a line in `state/weekly/cost.jsonl`, and the end of each report shows its own cost and that of the last 30 days.

**Issues.** The workflow opens at most one issue per report:
- *not sent yet*: nothing went out by Sunday noon UTC, or the tries or the money are used up. The text names the last state.
- *did it arrive?*: the run ended while the email was being sent. There is never an automatic second email. If it did not arrive, start the workflow with `send`.

**Weekday saver.** On weekdays one short start keeps the DRAM prices of the day and the direct news feeds, which would be gone by Friday. Another reads the notes of Mirae Asset: since 23 December 2026 its page is open to visitors from abroad only on Korean working days from 7:30 to 18:00. Both go to `state/weekly/saver/`. No email, and no AI except about a cent for a new note. Only the AI's answer is stored, not the text of the note: the repository is public.

**Every December.** Add the market holidays of the coming year in `src/weekly/period.py` and the known dates in `src/weekly/calendar.py`. The report says so when a list runs out.

## Source criticality / retry policy (`src/state.py`)

Three tiers:
- **CRITICAL** (5× retry, 🚨 banner on failure): yfinance, Anthropic API, Naver Finance
- **IMPORTANT** (3× retry, cached stale fallback): Finnhub, Korean broker PDFs, EDGAR feeds, DART. Transcript scrapers (Yahoo Finance + Motley Fool + IR) degrade gracefully per-source rather than retrying
- **NICE_TO_HAVE** (1× retry, skip silently): RSS feeds, web scrapers, Google News

Backoff: 1s → 3s → 9s → 27s → 81s exponential. Cached fallback for IMPORTANT/CRITICAL uses `state/cache/<source_id>.json` keyed by sanitized source ID.

## Local development

```bash
# Clone + install
git clone <your-repo-url>
cd memory-cycle-brief
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Set env vars (or use .env + direnv)
cp .env.example .env
# Edit .env with your keys

# Run the deep tier locally (slow — pulls transcripts + PDFs)
set -a; source .env; set +a
python -m src.deep_tier

# Run the fast tier locally (will send email!)
python -m src.fast_tier

# Or run the legacy single-shot entry (kept for ad-hoc local testing)
python -m src.main
```

To test the pipeline end-to-end without sending email, comment out the `send_email(...)` call in `src/fast_tier.py` and inspect the HTML output written to `state/failed_send_*.html`.

## Model lifecycle

`config.py` uses tier aliases (`haiku`, `sonnet`) by default. These auto-resolve to Anthropic's current recommended version per tier; when a specific dated version retires, the alias rolls forward automatically without code change.

Override paths in `HAIKU_MODEL_OVERRIDE` / `SONNET_MODEL_OVERRIDE`:

| Case | Override value |
|---|---|
| Pin to specific version for reproducibility | e.g. `claude-haiku-4-5-20251001` |
| Drop Sonnet for cost (use Haiku for everything) | `SONNET_MODEL_OVERRIDE=haiku` |
| Upgrade Layer 3 to Opus (~3-5× cost) | `SONNET_MODEL_OVERRIDE=opus` |
| Bridge a new-generation regression | pin to prior dated version temporarily |

The validation table at the bottom of every brief surfaces the resolved model name + any retry attempts, so model deprecation issues become visible without breaking the pipeline.

## Trigger framework editing

All indicators in `INDICATORS = [...]` in `config.py`. Each `Indicator` dataclass has:
- `id`, `tier`, `name`, `description`, `what_to_look_for` (plain-English summary)
- `sources` (list of source labels)
- `trigger_patterns` (list of phrase strings the Haiku triage detects)
- `trigger_numeric` (dict of computed thresholds)
- `cadence` (e.g. "2 articles within 14 days")
- `stitching` (how multiple sources combine)

To sharpen a trigger after observing false positives/negatives:
1. Edit the indicator's `trigger_patterns` list (add or remove phrases)
2. Adjust `cadence` if needed
3. Update the `trigger_numeric` thresholds
4. The Layer 1 digester prompt picks up the changes automatically on next run (TRIGGER_REFERENCE_BLOCK is rebuilt at import time)

For Indicator 3 broker tiers, edit `BROKER_AUTHORITY_TIERS` in `config.py` — same dataclass-driven flow.

## Repo file layout

```
.
├── .github/workflows/
│   ├── deep_tier.yml      # 08:00 UTC daily
│   ├── fast_tier.yml      # weekday 11:00/11:30/12:05 UTC
│   └── weekly.yml         # 24 timers, one per hour; the report from Friday 22:00 UTC on
├── src/
│   ├── config.py
│   ├── state.py
│   ├── deep_tier.py
│   ├── fast_tier.py
│   ├── main.py
│   ├── diagnostics.py
│   ├── data/
│   ├── analysis/
│   ├── email_module/
│   └── weekly/            # the weekly report; start with run.py and start.py
├── state/                 # auto-managed; commits via workflows
├── requirements.txt
├── .env.example
├── README.md              # overview
├── SETUP.md               # this file
└── DEPLOYMENT_GUIDE.md    # non-developer walkthrough
```
