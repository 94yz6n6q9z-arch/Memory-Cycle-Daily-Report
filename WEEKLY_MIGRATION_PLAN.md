# Weekly migration plan

*For approval. This file is the only change: no code, workflow, setting or saved data was touched, and the daily report keeps running as before. Written 27 December 2026 against `main` at `1a8d299` (v3.47.0).*

**Contents:** 1 Summary · 2 Decisions · 3 What the history shows · 4 Faults to fix first · 5 The two options compared · 6 Audit of every daily assumption · 7 Target design · 8 The weekly report · 9 Phases, sample, cutover, rollback · 10 Risks · 11 Test baseline · 12 Corrections and open points

---

## 1. Summary

**Goal.** Replace the daily email with one weekly report.

**Recommended way (not yet decided, see section 2).** Keep collecting data and updating signals every day, without sending anything. On Saturday morning, after the US Friday close, write and email one report about the whole week. In between, send a short alert only when something major breaks.

**Why not simply mute the weekday emails?** Saturday's email would still be a daily brief about Friday. The writing rules tell the model to cover today only (`src/analysis/llm_summarizer.py:1892`), earnings older than two days may not lead (`:520–595`), and the news window is 36 hours. Monday-to-Thursday news would be collected and then left out.

**What the audit found**

1. **There is no alert system today.** `src/priority_alerter.py` exists, but no workflow ever started it. Midweek alerts have to be built, not kept.
2. **The daily report has live faults that a weekly report would inherit.** Some affect signals: analyst downgrades counted again every day, October capex calls that never reached the capex signal, contract prices not extracted since 8 August. They should be fixed first (section 4).
3. **Jobs start hours late.** In the last six weeks the overnight job started 6 to 21 hours after its scheduled time. "Saturday morning" needs a Friday-night start and spare attempts.
4. **A silent outage already cost five weeks.** From 8 October to 13 November no report went out on 32 publishing days, and nothing warned about it. A weekly report needs a watchdog.
5. **Separating collection from writing is safe.** In 169 recorded runs (4,151 signal verdicts), 18 of the 25 signals never changed after the per-signal step. All 157 differences are in the other seven, whose final status is set by fixed rules in code. Those rules can run without the writing step.

**Timeline.** The build is roughly three hours of coding-session time. The calendar is set by your reviews and by three trial Saturdays: 16, 23 and 30 January 2027. Proposed switch: **Saturday 6 February 2027**.

**Undo.** One setting switches back to the daily email at the next run. Daily data keeps being saved the whole time.

---

## 2. Decisions needed from you

| # | Question | Recommendation | If you choose otherwise |
|---|---|---|---|
| 1 | Collect daily and report on Saturday, or make everything weekly? | Collect daily | Everything weekly saves a few dollars a month but loses most of the week's news and most daily DRAM price prints (section 5) |
| 2 | Fix the live faults on the daily report first, even if some signals change? | Yes. You see a before/after for each fix that can move a signal | The weekly report starts with wrong inputs, and later corrections look like market moves |
| 3 | Which midweek alerts, and where? | Email only, five triggers (section 7.6). On past data: 11 alert days in seven months, 8 of them in July and August | Phone push is possible but needs a separate service |
| 4 | How firm must Saturday morning be? | Start with GitHub's own scheduler, first attempt Friday 22:17 UTC. If a trial misses Saturday noon (Central European time), add an outside timer | An outside timer from day one is punctual, but a GitHub key is then stored with another service |
| 5 | Three trial Saturdays next to the daily report, then switch on 6 February? | Yes, and email you the trial reports marked "TRIAL" | Two trials allow 30 January, with less proof |
| 6 | Detail cards for all eight indicators every week, or only for signals that moved or are close to a trigger? | Only those; the rest get one line each | All eight every week: longer, and mostly unchanged text |

**Defaults I will apply unless you object**

- A report week runs from Friday close to Friday close and is named after that Friday.
- A phase change needs two *different* trading days, in both directions. Today entering Phase 5 needs two runs, which can fall on the same day, and leaving it needs one.
- If the writing step fails, the weekly report is held and retried. It is never sent half-empty.
- Weekday runs keep judging signals with the small model, as today.
- The daily path stays in the code for eight weeks after the switch.

**One input needed, only if you want SEC filings back:** the SEC expects a contact address in each request. Please name one for this purpose. The private recipient address will not be used by default.

---

## 3. What the history shows

Measured from 180 saved runs on 160 days (17 May to 26 December 2026) and 36 run logs (14 November to 26 December).

| Question | Result | What it means |
|---|---|---|
| How often do signals change? | 65 changes: 37 up, 28 down | About two a week |
| Would a Saturday-to-Saturday comparison catch them? | Not all. Counted once per signal and week, there were 39 moves in 27 comparable weeks: 33 lasted, 6 reversed within the same week | The report must show the path, not only start and end |
| How many weeks had no change? | 8 of 27 | The report needs a good quiet-week form |
| How long would a change wait for Saturday? | 2.6 days on average, 5 at most | Acceptable, with alerts for the big ones |
| Large SK Hynix days (4% or more) since 29 July | 23, of which 16 were not a Friday | A "last session" check would miss most of them |
| How much of a week's news does a Saturday run catch? | 9–21% of the relevant items the week's runs kept | Saturday-only collection is not enough |
| New evidence per signal | 86% of daily signal checks had no new matched news or document | Most days confirm; they rarely decide |
| Google News refusing requests | In 15 of 36 runs; worst day 41 of about 85 searches | Spreading collection over six days protects the week |
| Saturday delivery, last seven | One at 00:37 UTC, the others between 12:55 and 18:06 UTC | Not yet a morning report |

---

## 4. Faults to fix first

These exist in the daily report today. "Before weekly" means the weekly report would be wrong or unreliable without the fix.

| # | Fault | Evidence | Fix | Before weekly |
|---|---|---|---|---|
| F1 | **The run guard can block every report.** A new run stops if any earlier run still looks active, with no age limit. Manual starts are blocked too, although the log text says they are not (`.github/workflows/fast_tier.yml:239–307`, `:335`). | 8 October to 13 November: every run deferred to stuck run #787 and ended "successfully". 32 publishing days lost, no warning. | Ignore runs older than two hours; let manual starts through; add the watchdog (7.6) | Yes |
| F2 | **Analyst revisions are counted again every day, and the fixed rule meant to act on the total never works.** Each run adds one more point for the same monthly reading (`src/analysis/signal_scoring.py:444–481`). The rule looks for field names the score does not contain (`src/analysis/computed_verdicts.py:82`), and its test uses the same wrong names. | 210 of 301 stored entries are repeats. Micron stands at −21 against a limit of −15, all from one December reading. Since 21 December the email shows Micron as "FIRED" in section 5b and "Partially fired" in the signal table. | **In this order:** one entry per ticker, month and direction; clean the stored repeats; then repair the rule. The other way round, the signal would fire falsely. | Yes |
| F3 | **Contract-price extraction crashes.** Two built-in press releases lack a date field (`src/fast_tier.py:2027–2059`). | 35 of 36 runs. Last contract signal: 8 August. The forecast in use dates from 31 March. | Handle missing dates; re-read the missed press releases | Yes |
| F4 | **The per-signal step never sees the previous status.** It reads field names that are not in the saved file (`src/fast_tier.py:929–932`). | "Unknown" in all 4,151 verdicts. | Read the right fields; compare a few days before and after | Yes |
| F5 | **October capex calls never reached the capex ledger.** Documents are read for two days only (`src/fast_tier.py:508`), and the outage covered those days. | The documents exist in `state/digests/`. The ledger still shows 7 August for Microsoft and Meta, 11 August for Amazon, 22 July for Alphabet. | Re-read the stored documents once; then read "since last successful run" | Yes |
| F6 | **The evidence store and the report disagree on two signals.** The store is written before the fixed rules run (`src/fast_tier.py:1076`, rules at `:1111` and `:1312`). | 26 December: competitor "Partially fired" in the store, "Fired" in the report; DRAM price "Not fired" and "Partially fired". | Apply all rules first, then save once (7.2) | Yes |
| F7 | **DRAM forecasts for 2027 cannot be recorded.** The prompt allows only the four quarters of 2026 (`src/analysis/llm_summarizer.py:3261`). | Read in code; hidden by F3 today. | Build the list from the date | Yes |
| F8 | **The event calendar is empty.** The hand-kept list ends on 24 September (`src/config.py:2432–2536`). | "0 upcoming events" in all 36 runs. | Fill 2027; take earnings dates from Finnhub, which the code now discards (`src/data/finnhub.py:97–121`) | Yes |
| F9 | **The cycle chart draws Phase 5 wrongly.** The base-case line runs backwards, from today to a "peak" dot in June drawn at today's price (`src/analysis/chart_generator.py:424–440`, `:534–551`). | Confirmed by rendering it from the saved state. | Draw forward to the expected trough; label it "trough" | Yes |
| F10 | **News sorting is cut off.** The answer hits its length limit. | 26 of 36 runs. | Split into two smaller calls | Yes |
| F11 | **The email goes out before the state is saved** (`fast_tier.yml:380`, `:468–482`). If saving fails, the next run sends again. The rescue copy of a failed email is lost. | Read in code. | Save "sending" first, then send, then save "sent" | Yes |
| F12 | **Prices can be read while US markets are open.** The code does not check. | 34 of 180 runs fell in US trading hours, 11 of 14 in November. | Drop an unfinished US session | Yes |
| F13 | **Forward P/E has no live values.** The signal stays "Fired" from memory. | All 36 runs. | Show "no live data since …"; find a working source | Show yes, source later |
| F14 | **SEC filing feeds are refused.** Probable cause: requests go out without the contact details the code prepared (`src/data/news.py:182–186`, `:356`). | 6 feeds, all 36 runs. | Send the prepared header with an address you choose | No |
| F15 | **Placeholders crowd out documents.** Each run writes "nothing new" files per company (`src/analysis/digester.py:1051–1094`). | 13 of the last 14 documents. | Keep only the newest per company | Yes |
| F16 | **Base and bull scenarios show 0%.** The price (−58.9% from the high) is already below their expected lows (−57.5% and −50%). | 26 December. | Say "already passed" instead of 0%; whether to move the levels is your call | Wording yes |
| F17 | Smaller items: LPDDR contract history is never saved (`fast_tier.yml:448`); ties between competitor figures are broken at random (`src/analysis/competitor_aggregator.py:200`, `:205`); no Korean holiday calendar (`src/data/prices.py:146–167`); a failed overnight job is silent; the overnight job lacks the Finnhub key it needs for earnings dates (`deep_tier.yml:218–231`). | LPDDR file absent from `data/`; 25 December prices flagged stale because Korea was closed. | One small fix each | Mostly |

---

## 5. The two options compared

| | **A. Collect daily, report weekly** (recommended) | **B. Everything weekly** |
|---|---|---|
| Signal quality | Same logic and same rhythm as today | Counters slow down five- to sixfold; several rules lose their meaning (6.1) |
| DRAM spot prices | Every print kept | The source shows only the latest print, so about four of five are lost for good. Replayed on 30 past weeks, the price matrix would have shown another column in 3 of them |
| News | Six chances to collect; duplicates removed | One chance. Google searches look back two days; Korean filings and broker notes three |
| Midweek breaks | Seen the same or the next day | Seen on Saturday, or never if they reverse |
| If one run fails | One day is lost and flagged | The whole week is lost |
| Cost | About $8–9 a month | About $4–6 a month (today: about $11) |
| Complexity | More to build: silent mode, week memory, alerts | Fewer jobs, but almost every time window and counter must be rewritten |
| Going back to daily | Immediate; daily data is current | Slow; the daily history has gaps |

Cost does not decide this. A keeps the evidence; B saves a few dollars.

A middle way (collect daily, judge signals only on Saturday) would save another $2 a month and change how signals behave. It can be looked at after a few months of weekly reports.

---

## 6. Audit of every daily assumption

**How the pipeline works today.** An overnight job ("deep tier") reads transcripts and broker notes. The main job ("fast tier") then collects news and prices, judges 25 signals with a small model (*per-signal step*), applies fixed rules in code, writes the brief with a large model (*writing step*), emails it and saves its state to the repo.

**How to read the tables.** "A" is daily collection with a weekly report; "B" is everything weekly. References are `file:line` at `1a8d299`.

**Coverage.** All 5 workflows and the 41 modules in `src/` that hold time, run or wording logic were read. The other three (two quarterly research jobs and one retired source) do not depend on the rhythm.

### 6.1 Logic that counts runs

This is the most dangerous group: the code counts how often the job ran, not how much time passed.

| # | Where | What it does now | What breaks | Proposed treatment |
|---|---|---|---|---|
| R1 | `src/analysis/phase_detector.py:455–491`, `src/config.py:2779–2814` | Phase 4→5 needs the conditions in two runs in a row. The second run confirms, whatever the gap. | A: two runs on one day count twice. This happened on 8 August (07:47 and 14:33 UTC, same Friday close). B: confirmation takes a week. | Count different trading sessions. Reruns on one session never count. |
| R2 | `src/analysis/phase_detector.py:358–390` | Phase 5→4 reverts at once, on one run's closing price. | A: one odd close can flip it. B: only Friday's close counts. | Same rule as R1: two different sessions. |
| R3 | `src/data/prices.py:669–683` | Relative strength is released after "5 consecutive sessions", but the code adds one per run and stores no date. | A: reruns and missed days miscount. B: release takes five weeks. | Recompute the count from price history by date. |
| R4 | `src/analysis/tape_circuit_breaker.py:480–490`, `:577–592` | The tape alarm changes level on the last close this run saw. "Since" is the run date. | A: a missed day can skip a step. B: an alarm that eased before Friday is never seen. | Replay every session since the last one evaluated, in order. Date levels by session. |
| R5 | `src/analysis/signal_scoring.py:444–481` | Each run adds a point for the same monthly analyst reading (F2). | A: overcounts as today. B: Micron would fall from −21 to about −4 with no market reason. | One entry per ticker, month and direction. |
| R6 | `src/data/news.py:2126` | Warns after 75 runs without an LPDDR price direction. | B: 75 runs become 17 months. | Warn after 90 days. |
| R7 | `src/analysis/news_event_extractor.py:62–63` | Warns after five failed runs. | B: five weeks. | Warn after three days, and note it in the report. |
| R8 | `src/state.py:1212–1221`, shown at `src/email_module/template.py:2050–2073` | Keeps the last 12 captive-ratio readings and says "over the last N readings". | Twelve readings are two weeks in A and twelve weeks in B. | Keep one per week for 26 weeks; say "weeks". |
| R9 | `src/config.py:2953`, `src/fast_tier.py:2046` | At most 10 articles per run are read for prices. | B: 10 a week instead of 60. | A: unchanged. |
| R10 | `src/data/korean_brokers.py:128` | At most 5 broker notes per run. | B: 5 a week instead of up to 30. | A: unchanged. |
| R11 | `src/analysis/digester.py:1051–1094` | Writes a "nothing new" placeholder per company and run. | A: a week of placeholders in front of the writer. | Keep the newest per company (F15). |

### 6.2 Logic that counts rows or trading sessions

| # | Where | What it does now | What breaks | Proposed treatment |
|---|---|---|---|---|
| S1 | `src/data/prices.py:467–528` | "1W" is five sessions back, "1M" 21. | In holiday weeks "1W" is not "since the last report". | Add a "since last report" column by date; keep the others. |
| S2 | `src/data/cycle_matrix.py:358`, `:380–389`, `:733` | The 12-week high and weekly change use the last 12 or 2 *rows*. | After a gap the window stretches: it covers 16 weeks right now. | Select by date; say so if a week is missing. |
| S3 | `src/analysis/llm_summarizer.py:3139–3156`, `src/config.py:2892` | Big movers: 4% or more in the last session. | A Saturday report would show only Friday. | Check every session since the last report; show the date. |
| S4 | `src/data/prices.py:146–167` | The expected Korean session skips weekends only. | Holiday weeks look like stale data. | Add Korean and US holidays. |
| S5 | `src/fast_tier.py:546` | Relative strength is checked on the last close only. | A: fine if no day is missed. B: a midweek break is missed. | Replay with R3 and R4. |

### 6.3 Logic that counts calendar time

| # | Where | What it does now | What breaks | Proposed treatment |
|---|---|---|---|---|
| C1 | `src/data/news.py:189`, `src/fast_tier.py:411–417` | News from the last 36 hours. | Already loses weekend news on Mondays. B: loses 5½ of 7 days. | Window = since the last successful collection plus 6 hours; remove duplicates by link. |
| C2 | `src/data/news.py:462` | The Google search itself is limited to two days (`when:2d`). | Raising C1 alone changes nothing here. | Set it from the same window. |
| C3 | `src/data/news.py:196`, `:757–758`, `:1585–1588` | A spot price older than 36 hours is marked stale and cannot fire a signal. | A late Saturday, Sunday or Monday run would call Friday's price stale although no newer one exists. | Stale only when a newer print should exist (publishing days). |
| C4 | `src/fast_tier.py:508`, `src/state.py:562–600` | Reads documents from the last two days. | Calls digested Monday to Wednesday miss a Saturday report. Already happened (F5). | Signals: since last collection. Writer: since last report. |
| C5 | `src/analysis/digester.py:1043–1049` | A document is stored only in the folder of its first day. | Together with C4 it disappears after two days. | Track by document; mark when used in a report. |
| C6 | `src/state.py:182–215`, `:226–280`, `:372–400` | A 24-hour change log drives banners and the "new today" list. | Weekday changes are gone by Saturday. Simply using 7 days is unsafe: the log drops a second move in the same direction and hides moves that reversed. | Build the week's changes from the new daily signal history (7.3). |
| C7 | `src/analysis/llm_summarizer.py:520–595`, `src/config.py:2950` | Earnings older than two days may not lead. | Monday-to-Thursday results could not lead on Saturday. | "Since the last report." |
| C8 | `src/analysis/phase_detector.py:244–262` | Condition A must hold for 5 days; any failing run resets it. | A: works. B: judged on Fridays only. | Keep the days; evaluate per session. |
| C9 | `src/analysis/signal_scoring.py:338–348`, `:684–688` | "New" analyst actions means the last day. | Saturday would show Friday only. | "Since the last report." |
| C10 | `src/analysis/signal_scoring.py:397–416` | Price-target changes compare with the target stored before the batch. | B: two cuts by one broker in a week are both measured against the old target. | Process in date order. |
| C11 | `src/data/dart.py:60`, `:96`; `src/data/korean_brokers.py:527`, `:589` | Korean filings and broker notes: three days back. | B: loses four of seven days. | Since last collection, at least three days. |
| C12 | `src/analysis/prose_cache.py:47`, `:121–173` | Each signal's text is rewritten every 7 days. | A weekly report could show week-old text as new. | Switch off for the weekly writer. |
| C13 | `src/analysis/news_event_extractor.py:262`, `:326–345` | Removes duplicates within one day; the event date is the extraction time. | The same event appears on several days of the week. | Remove duplicates across the week; keep the published date. |
| C14 | `src/data/lab_blog_scrapers.py:333–390`, `:550` | Posts with only month and year are dated to the 1st. | They almost never pass the 36-hour window. | Use the date first seen. |
| C15 | `src/analysis/signal_reasoner.py:415–418`, `src/config.py:295`, `:377–384` | Rules such as "2 articles in 14 days" or "within 48 hours" go to the model, but article dates do not. | The model cannot check them, and it matters more over a week. | Pass published dates. |
| C16 | `src/fast_tier.py:1570`, `src/config.py:2539–2562` | Events within 90 days. | The window is fine; the list is empty (F8). | Refill; order by next week, next month, later. |
| C17 | `src/fast_tier.py:2160–2220` | First-party capex guidance is read from today's log only. | A missed day loses it. | Since last collection. |

### 6.4 "Once a day" guards and comparisons with the last run

| # | Where | What it does now | What breaks | Proposed treatment |
|---|---|---|---|---|
| G1 | `deep_tier.yml:153–173`, `src/deep_tier.py:99–121` | Stops if it already ran today (UTC date). | In December three runs started after midnight and were filed under the next day. On 16 December that day's own run then skipped, and its DRAM price was never recorded. | Key by the collection slot, not the start date. |
| G2 | `fast_tier.yml:209–219`, `src/fast_tier.py:283–291`, `src/state.py:118–154` | Stops if today's brief was sent. | A rule like "today is Saturday" could lose a whole week the same way. | Weekly ledger by week-ending Friday; send if still open, until Monday. |
| G3 | `fast_tier.yml:223–231`, `src/fast_tier.py:302–330` | Skips if the overnight job did not run today. | One failed overnight job would cancel the weekly report. | Use the latest documents and note the gap. |
| G4 | `fast_tier.yml:239–307` | Defers to any earlier active run (F1). | Can silently cost a week or a month. | Two-hour age limit plus watchdog. |
| G5 | `src/fast_tier.py:198–257` | Each scheduled run resets the code to `main` before it starts. | Weekly code tested from a branch would silently run the code from `main`. | Reset only when already on `main`. |
| G6 | `src/fast_tier.py:173–195` | One saved snapshot, overwritten each run, is the only "before". | A Saturday report would compare with Friday. | Separate baseline, saved only after a report is sent. |
| G7 | `src/analysis/computed_verdicts.py`, applied at `src/fast_tier.py:1041–1051` and `:1366–1376` | The up-only lock (capex) and the reversal rule compare with the last run, before and after writing. | A: works. B: compares with last week. | Keep on the daily side; on the weekly side check only (7.2). |
| G8 | `src/fast_tier.py:874–904` | Peak coincidence uses the previous run's statuses. | A: none. B: a week old. | A: unchanged. |
| G9 | `src/analysis/signal_reasoner.py:132–157` | Analyst scores are saved *inside* the per-signal step. | If weekdays ever skip that step, scoring stops too. | Move saving into collection. |

### 6.5 Schedules and workflows

| # | Where | What it does now | What breaks | Proposed treatment |
|---|---|---|---|---|
| W1 | `deep_tier.yml:99–101` | Monday to Saturday 06:33, 07:03, 07:33 UTC. | Starts 6–21 hours late. | Keep Monday to Friday for collection. Add Friday 22:17 UTC for the weekly report; the Saturday slots and one on Sunday become its spares. |
| W2 | `fast_tier.yml:76`, `:97–99` | Starts after the deep tier; spares 07:03, 07:33, 08:03 UTC. | Same. The link matches the exact workflow name, so renaming a workflow breaks it. | Keep the link and the names. The run decides itself: collect or report (7.1). |
| W3 | `fast_tier.yml:172`, `:375` | A manual start forces a full run *and an email*. | A test run would send a report. | Manual choices: collect, preview (no email), send. |
| W4 | `fast_tier.yml:130`, `src/config.py:2713` | 55-minute limit; 8-minute wait for the cheaper batch service. | A weekly run can wait longer. | 30-minute wait for the weekly writer, then a direct call. |
| W5 | `fast_tier.yml:448`, `deep_tier.yml:269` | Saves `state/` and `data/dram_*.csv`. | LPDDR file is missed (F17). | Add it. |
| W6 | `fast_tier.yml:489–494` | Opens an issue only when a step fails. | A "successful" skip is silent (F1). | Watchdog (7.6). |
| W7 | `deploy_from_release.yml:147–153` | Copies a release into `main`, except workflows and state; never deletes. | An old release would overwrite the weekly code. Workflow changes need a direct commit. | Make a new release right after the merge; do not deploy older ones. |
| W8 | `context_length_research.yml:36`, `inference_arch_research.yml:37` | Quarterly, next on 1 January. | Independent of the rhythm. | None. Avoid switching on that day. |

### 6.6 Collection limits

| # | Where | Limit now | What breaks | Proposed treatment |
|---|---|---|---|---|
| L1 | `src/data/news.py:495` | 15 results for each of about 85 searches | B: busy searches overflow | A: unchanged |
| L2 | `src/data/news.py:1738–1788` | The spot page shows only the latest print | B: about 4 of 5 prints lost for good | A: unchanged; flag missing days |
| L3 | `src/analysis/llm_summarizer.py:949`, `src/config.py:2606` | 120 items sorted per run, answer often cut off (F10) | B: about 800 kept items a week do not fit | Save each day's sorted result; the weekly writer reads all six |
| L4 | `src/analysis/llm_summarizer.py:1240`, `:1255`, `:1259` | The writer sees 50 news items, 30 analyst actions, 20 price comments | A week holds far more | Merge duplicates, rank, pass about 80 dated items grouped by theme |
| L5 | `src/analysis/signal_reasoner.py:123–127`, `:405–414`, `:419` | 20 articles, 10 documents, 8,000 characters per signal | Fine per day | A: unchanged |
| L6 | `src/analysis/news_event_extractor.py:50–51` | 150 items | B: not enough | A: unchanged |
| L7 | `src/analysis/llm_summarizer.py:2837–2838` | 2–3 headlines per indicator card | Too few for a week | Up to 5, with dates |

### 6.7 Signals grouped by how they move

| Group | Signals | Weekday need |
|---|---|---|
| Prices, every session | Relative strength, forward P/E, DRAM price matrix, spot/contract spread, tape alarm, phase | Daily prices are essential |
| News and events | Efficiency shock, demand cuts, demand-destruction language, lead times, OEM inventory, long-term contracts, insider sales, layoffs | Daily collection; judged daily as now |
| Earnings and quarterly data | Capex parabolic, capex/cash flow, capex plateau, EPS miss, supplier inventory, equipment orders, capex slashed, guidance cuts, contract decline, negative price prints | Must not depend on a two-day window (C4, C7, C17) |
| Rolling sums | EPS revisions (7 and 30 days) | Dates must be the broker's dates, each event once (F2) |
| Watch items | Captive ratio, competitors, ADR | Recomputed each run; lookbacks of 30 to 180 calendar days are safe |

### 6.8 Prompts

| # | Where | Daily wording or rule | Proposed treatment |
|---|---|---|---|
| P1 | `src/analysis/llm_summarizer.py:1849–1886` | "Daily institutional briefing", "triggers that fired today" | New weekly prompt. The daily one stays untouched for rollback |
| P2 | `:1887–1895` | Same-day news only; "covers TODAY" | "Covers the report week"; every item carries its date |
| P3 | `:1899–1911` | Earnings repeats are not news | Keep, measured against the last *report*, and enforced in code by event ID |
| P4 | `:1266`, `:1281`, `:1624–1655` | "Big movers today", "yesterday's brief", "change vs yesterday" | "This week", "last report" |
| P5 | `:1806–1847` | "Transitions, last 24 hours" | The week's change table, computed in code |
| P6 | `:2024–2069` | Probabilities move per event "today" | One update a week against the last report. Code sets the allowed range and corrects anything outside it |
| P7 | `:2131–2143` | Peak month "unchanged vs yesterday"; urgent rules | "vs last report"; urgent items become alerts |
| P8 | `:3058–3136` | If the model is down, sends a near-empty report with May figures | Weekly: hold, retry, warn |
| P9 | `src/analysis/signal_reasoner.py:237–320` | "Fired today", "prior status (yesterday)" | Stays daily. Correct the previous status (F4) and add article dates (C15) |
| P10 | `src/analysis/news_event_extractor.py:186–194`, `src/data/news.py:1016` | "Today's feed", "daily brief" | Harmless while collection is daily; reword later |
| P11 | `src/config.py:801–823`, `:864–866`, `:1204–1207`, `:1261` | Indicator text such as "every day", "computed daily" | Keep the rules; move the display wording into the template |
| P12 | `src/config.py:530`, `:785`, `:989`, `:2741–2768` | Fixed 2026 earnings dates and May 2026 baseline figures | Take dates from the calendar; show the age of each baseline |

The internal field `evidence_for_change_vs_yesterday` keeps its name. Many tests and saved files use it, and readers never see it.

### 6.9 Email template and wording

| # | Where | Now | Weekly |
|---|---|---|---|
| E1 | `src/email_module/template.py:223`, `src/fast_tier.py:1702`, `src/email_module/sender.py:49` | "Memory Cycle Daily Brief" in title, subject and plain text | "Memory Cycle Weekly — week ending Fri 5 Feb" |
| E2 | `template.py:135` | Time of the run | Week covered, "prices as of", coverage |
| E3 | `template.py:247–301` | Banners only for changes in the last 24 hours, at most four | Replaced by the "signals that moved" table; the tape alarm stays on top |
| E4 | `template.py:333` | "Position moves day-to-day" | "vs last week" |
| E5 | `template.py:346` | "Tier indicators — daily status" | "Scoreboard, vs last report" |
| E6 | `template.py:508–577`, `:971`, `:1318` | "NEW TRIGGER EVENT", "No new trigger events today", "No new developments today" | Drop; a quiet signal gets one line |
| E7 | `template.py:1639`, `:1692`, `:2016`, `:2072` | "Today's score", "TODAY" | "As of Friday", with last week's value |
| E8 | `template.py:1189–1197`, `src/analysis/adr_aggregator.py:281` | ADR text still "expected June–July 2026" | Correct, or hide while nothing is pending |
| E9 | `template.py:3558–3561` | "New broker actions today" | "Analyst moves this week", dated |
| E10 | `template.py:454–471` | Full source table for this run | Short coverage line; details only for problems |
| E11 | `template.py:341`, `:2269`, `:2885–2890` | Charts sit inside the email text. The code's own note says Gmail cuts messages above about 102 KB (`chart_generator.py:463–469`); the cycle chart alone is about 170 KB. | Attach charts as inline images; keep the text below 90 KB, checked by a test |
| E12 | `template.py:273–295` | Capex downgrade shown as late-cycle progress when the plateau signal is active | Keep, also in the weekly table |

### 6.10 Charts

| # | Where | Issue | Treatment |
|---|---|---|---|
| H1 | `src/analysis/chart_generator.py:424–440`, `:534–551` | Phase 5 base line runs backwards (F9) | Fix; add last week's position |
| H2 | `:583`, `:755`, `:865`, `:1324` | "TODAY", "current" | "As of Fri", plus a lighter dot for last week |
| H3 | `:938` | Fixed text "spot peaked early Feb 2026" | Compute from the data |
| H4 | `:997–1007` | The captive-ratio chart keeps no history | Use the weekly history (R8) |
| H5 | `:61–103`, `src/fast_tier.py:1530` | A one-year chart is drawn but never shown | Stop drawing it |

### 6.11 Alerts

`src/priority_alerter.py` (267 lines) was never connected to a workflow, and its state file never existed. It covers only broker actions on three stocks, and it changes the shared analyst scores while running. `ROADMAP.md:527` records it as dropped because "12-hour notification latency between fast-tier runs is acceptable". With a weekly email that reason no longer holds. Treatment: retire it and build the small rule-based alert in 7.6.

### 6.12 Cost

Estimated from measured prompt sizes at list prices, not from invoices.

| | Per run | Per month |
|---|---|---|
| Today | about $0.42 | about $11 |
| A: silent weekday or Saturday collection | about $0.28 | about $7.50 |
| A: weekly writer | about $0.25 | about $1 |
| B: one larger weekly run | about $1 | about $4–6 |

GitHub run time is free for a public repo. The overnight job also loads about 18 pages a day through a paid proxy, which A leaves unchanged. Two quarterly research jobs (about $10.50 a quarter together) are unaffected.

### 6.13 Tests that will need attention

More than 40 test files contain rhythm wording; most only need a weekly twin. The daily tests stay valid while the daily path exists.

| Test file | Why |
|---|---|
| `tests/test_trigger_log_24h.py` | 24-hour log; add week-change tests |
| `tests/test_v3_41_5_exec_brief.py:144` | Requires the words "covers TODAY" |
| `tests/test_v3_41_10_cards_and_banners.py` | Banner rule tied to 24 hours |
| `tests/test_v3_41_9_earnings_echo.py` | Two-day earnings rule |
| `tests/test_v3_39_11_source_of_truth.py` | 24-hour log passed to the writer |
| `tests/test_v3_4_11_phase5_detection.py`, `tests/test_v3_43_0_tcb_relstrength_plateau.py`, `tests/test_v3_4_6_2_relative_strength_calendar_fix.py` | Run-counted rules (R1–R4) |
| `tests/test_v3_4_9_cards_restructure_and_workflow.py`, `tests/test_v3_4_4_adr_and_rendering.py` | Require "TODAY" on cards; workflow schedule |
| `tests/test_v3_42_0_tcb_and_truth.py:142` | Invented field names hide F2 |

### 6.14 Documentation

`README.md` and `SETUP.md` still describe weekday runs, old times, a 30-minute alert job and a missing guide. `ROADMAP.md:769–770` calls the 24-hour log the main feedback channel for signal changes; the weekly change table takes over that role. All are updated in Phase 8, with a new entry in `CLAUDE.md` and `CHANGES.md`.

### 6.15 Saved state files

| File in `state/` | How it is kept today | Weekly treatment |
|---|---|---|
| `prior_state.json` | One copy, overwritten each run | Stays for daily comparison; the weekly report gets its own baseline (G6) |
| `brief_sent_dates.json` | By date, 90 days | Daily only; new weekly ledger (G2) |
| `trigger_events_24h.json` | 24 hours | Daily only; replaced by the change table (C6) |
| `indicator_evidence.json` | Updated after the per-signal step | Save after all fixed rules (F6) |
| `phase_state.json`, `tcb_state.json`, `rel_strength_state.json` | Last result only, dated by run or not at all | Add the last trading session evaluated (R1–R4) |
| `eps_revisions_running.json` | 60 days, saved inside the per-signal step | Remove repeats (F2); save during collection (G9) |
| `dhcr_state.json` | Last 12 readings | One per week (R8) |
| `capex_guidance_ledger.json`, `event_log.json` | By event date | Safe; catch up October (F5) |
| `indicator_prose_cache.json` | Text reused up to 7 days | Not used by the weekly writer (C12) |
| `deep_tier_diagnostics.json` | Date of the last overnight run | Key by collection slot (G1) |
| `digests/<date>/` | One folder per day | Track by document (C4, C5) |
| `extraction_log_*`, `news_dropped_*`, `layer2_audit_*` | One file per day, 439 files so far | Unchanged; read across the whole week where needed (C17) |
| "Consecutive failures" counters (LPDDR, event extraction) | Count runs | Count days (R6, R7) |
| Competitor, ADR and quarterly research state | Recomputed or quarterly | Safe |

### 6.16 Checked, no change needed

- Tape-alarm calculations (15, 20, 25, 250 sessions) use the full daily price history; only the level steps matter (R4).
- Transcript comparison, capex ledger rules and quarterly state are keyed by quarter or event date.
- 30-, 60-, 90- and 180-day pruning, and lookbacks for competitors, ADR and captive ratio.
- Estimate revisions from Yahoo (rolling 30 days), HBM price trend (90 days), matrix signal lookbacks (4 and 8 weeks, by date).
- Evidence that expires after 35 days (`src/state.py:780–790`).
- `src/main.py`: old daily entry point, called by no workflow. Remove in Phase 8.

---

## 7. Target design

### 7.1 One pipeline, three modes, one switch

| Mode | When | Does | Sends |
|---|---|---|---|
| **Collect** | Monday to Friday | Collects, judges signals, applies fixed rules, saves | Nothing, or an alert |
| **Weekly** | First run from Friday 22:00 UTC, after the US close; retried until Monday | Collects first, then writes from the whole week | The weekly report |
| **Daily** | Only while the switch says "daily" | Exactly as today | The daily brief |

The switch is a GitHub repository setting, `REPORT_CADENCE`, with the values `daily` and `weekly`. If it is missing, the value is `daily`. You can change it in the browser, without a code change.

One small function decides the mode from the clock, the switch and the ledger of sent reports. It is tested with late starts, midnight, summer time and holidays.

### 7.2 Signals are final before anything is written

Today some rules run before the writing step and some after it (`src/fast_tier.py:1041–1051`, `:1312–1333`, `:1366–1376`). In the new design all of them run once, before saving. The writing step receives finished statuses and only writes text. Before sending, code compares every status in the report with the saved one and refuses to send on a mismatch.

### 7.3 New records

All additive. Silent runs also keep the daily files current, so a return to daily starts from fresh data. Only the wording and the scenario probabilities would come from the last weekly report.

| Record | Content | Kept |
|---|---|---|
| `state/signal_history.jsonl` | One line per collection: trading dates covered, all statuses, phase, tape level, matrix position, scores. Filled backwards from the 180 past runs. | Always |
| `state/week_news/<friday>.jsonl` | Kept news with published and first-seen dates, category, matched signals | 8 weeks |
| `state/weekly/baseline.json` | Statuses, probabilities, prices and matrix position at the last *sent* report | Latest, plus 8 older |
| `state/weekly/reports_sent.json` | Week, sending or sent, time | Always |
| `state/collection_log.jsonl` | Per run: sources reached, gaps | 26 weeks |
| `state/alerts_sent.json` | Trigger, value, time | 1 year |

"This week" always means "since the last report that was sent". If a report is missed, the next one covers two weeks and says so.

### 7.4 Dates, late runs and holidays

- Every calculation gets an explicit "as of" date instead of the computer's clock. A Monday catch-up then still reports Friday's close. Sample reports from past weeks need the same change.
- Korean prices are as of the last Korean session, US prices as of the last US session, both printed in the header.
- If a source was down, the coverage line says which days are missing. A missing day is never treated as "nothing happened".

### 7.5 How the rules in `CLAUDE.md` are kept

| Rule | In the weekly design |
|---|---|
| "From here" numbers must follow "here" | Scenario lows stay tied to the high. The "from here" figure is computed at Friday's close when the report is built. Week-on-week comparisons use price levels, never last week's percentage. |
| If one case is computed, all are | Bear, base and bull come from one function and one close. Code checks their order. |
| Prompt rules decay, code checks do not | Every weekly rule that protects a status or number has a code check: statuses, dates, repeated earnings, probability range, wording. |
| Both legs need the check | Leg one: the daily save applies the rules. Leg two: the weekly report verifies them and refuses to send on a mismatch. |
| A downgrade needs a citable reversal | The change table prints the stored `REVERSAL:` text. A quiet week or a missed day can never lower a protected signal. |
| Derived numbers come from their source fields | "Weeks since", "months to trough" and weekly changes are computed from the dates printed next to them. |

### 7.6 Midweek alerts

Fixed rules only; no model decides or words an alert. At most one alert email a day, repeated only if the situation gets worse.

| Trigger | Past data, 17 May to 26 December |
|---|---|
| Tape alarm rises a level | 30 and 31 July |
| Phase change confirmed | 8 August (10 August at the earliest under the new rule) |
| SK Hynix or Micron closes 8% or more down in one session | SK Hynix: 3, 6 and 19 August, 25 November, 11 December. Micron could not be replayed here. |
| A Tier 1, 3 or 4 signal turns "Fired" and still is at the next day's collection. Excluded: relative strength and the watch items. | 21 May (recalibration), 21 July (layoffs, a false alarm; a fixed rule has blocked that case since), 28 August (EPS miss) |
| Health: no collection for two expected days, or no weekly report by Sunday noon UTC | Would have flagged the October outage within days |

**How fast?** An alert goes out when that day's collection ends. With today's delays that is the same evening or the next day, not within minutes. An outside timer (decision 4) would remove the hours of delay; the run itself takes about 25 minutes.

The health check runs in its own small workflow, so a stuck pipeline cannot silence it.

---

## 8. The weekly report

### 8.1 Page order

1. **Header.** Week covered, "prices as of", coverage line ("6 of 6 collections, SEC feed down").
2. **The week in brief.** Five to eight sentences: what changed, why it matters, what did not change.
3. **Scoreboard vs last report.** Phase, tape alarm, tier counts, three scenarios, each with last week's value.
4. **Signals that moved.** From → to, date, evidence, reversal text for downgrades. Moves that reversed within the week are listed too.
5. **Prices.** Week first, then since last report, 1 month, 3 months, 1 year; largest single days with dates.
6. **DRAM spot and contract.** Matrix with last week's position.
7. **Detail cards.** Only signals that moved, are partially fired, or are close to a trigger. All others one line each.
8. **News by theme.** Dated, repeats merged, linked to signals.
9. **Analyst moves.** The week's changes and the running score.
10. **What to watch next.** Next week's dates, distance to each trigger, what would reverse each fired signal.
11. **Alerts sent this week**, if any.
12. **Data health.** One line, longer only when something is wrong.

A quiet week shortens parts 2, 4, 7 and 8. It does not fill them.

### 8.2 Layout example

Real figures from the saved state for the week ending Friday 25 December 2026. The approval sample comes in Phase 5.

> **Memory Cycle Weekly — week ending Fri 25 Dec 2026**
>
> Prices as of Thu 24 Dec (Korea and US closed Friday) · 6 of 6 collections · SEC feed down
>
> **No signal changed this week.**
> - Phase 5 since 8 August
> - Tape alarm SELL since 31 July
> - SK Hynix ₩1,178,000: −3.8% on the week, −58.9% from the June high
> - DRAM spot $49.17: −4.2% on the week. The weekly average is 17.7% below its 12-week high (last week 13.3%)
>
> **Near a trigger:** the DRAM price matrix moves to its last column at −20%
>
> **Next:** dates for the coming week, from the refilled calendar

### 8.3 Keep, merge, drop

| Daily section | Weekly |
|---|---|
| Top banners | Keep the tape alarm; merge the rest into "signals that moved" |
| Executive summary | Keep, rewritten for the week |
| §1 Performance table | Keep, week first, plus "since last report" and largest days |
| §2 Cycle chart | Keep, corrected, with last week's position |
| §3 Tier table | Merge into scoreboard and "signals that moved" |
| §4 Top 8 detail cards | Keep only for moved, partially fired or near-trigger signals |
| §5 News | Keep, by theme, dated, repeats merged |
| §5b EPS revisions | Merge into "analyst moves" |
| §6 Calendar | Promote to "what to watch next" |
| §7 Source table | Shrink to one line; details only for problems |
| "New trigger event" labels, "no new developments today" | Drop |

---

## 9. Phases, sample, cutover, rollback

Work happens on a new branch, `weekly-migration`. The daily run saves data to `main` every day, so the branch is brought up to date before each phase. The live daily report changes only in Phase 0 (approved repairs) and Phase 7 (the switch). GitHub starts scheduled and manual jobs only from workflows on `main`, so trials need a merge with the switch still on "daily".

### Phase 0 — Repairs on the daily report *(needs decision 2)*
- Each repair goes to `main` as its own small change, after your OK.
- **Batch 1, no signal change expected:** F1, F8, F9, F10, F11, F15, the wording for F13 and F16, and F17 except the competitor ties.
- **Batch 2, may move signals:** F2, F3, F4, F5, F6, F7, F12 and the competitor ties. For each you get a before/after of the last stored days *before* it goes live.
- **Tests:** each fix gets a test that fails on today's code. The F2 test uses the real score format.
- **Done when:** each batch has passed two daily runs with only the approved differences.

### Phase 1 — Safety net
- Tests run on a copy of the state, never on the live files. The network is blocked.
- The 42 known failures and one import error are listed by name; any new failure stops the work.
- One command, run automatically on every push to the branch. Library versions are locked.
- **Reference run:** same inputs, fixed clock, stored model answers. The daily email and saved state must stay identical through Phases 2–4.

### Phase 2 — Week memory
- Add the records in 7.3 and fill the signal history from the 180 past runs.
- **Tests:** the history reproduces all 65 past changes, including the six reversals within a week. The daily output is unchanged.

### Phase 3 — Time logic
- R1–R8, S1–S5, C1–C17, G1–G9, and the "as of" date.
- **Tests:** replaying the past gives the same statuses, except for a short list you approve. Dropping any single day or a whole week ends in the same price-based state. Two runs on one day never count twice.

### Phase 4 — Weekly writer, email, alerts
- Modes and switch, final statuses before writing, weekly prompt, template, charts, alerts, watchdog, preview without email.
- **Tests:** the writer cannot change a status. No "today", "yesterday" or "daily" in the weekly text. Email text below 90 KB. Model down means hold and retry. A failed save never causes a second email.

### Phase 5 — Sample reports for your approval
Two reports from past data, readable on a phone:

| Sample | Why |
|---|---|
| **Week ending Fri 31 July 2026** | Busy: six signal changes, including a forward P/E move that reversed the next day, and the tape alarm going to SELL |
| **Week ending Fri 25 December 2026** | Quiet: no change, Korean holiday |

- **Exact:** signals, phase, tape alarm, DRAM prices, SK Hynix closes and documents come from the saved state.
- **Rebuilt:** past news was only partly stored, so that section is reconstructed from saved links and event logs and marked as such.
- **Needs access:** the full price table needs Yahoo Finance, which is blocked in the coding environment. Either you allow it there, or that table is reduced to stored prices.
- **Text:** the model key exists only in GitHub. The sample text is written in the coding session to the weekly template; the first text from the real pipeline comes in Phase 6.
- **Done when** you say the format is right. No merge before that.

### Phase 6 — Trial next to the daily report *(16, 23, 30 January)*
- Merge with the switch on "daily". The daily email must stay identical. Weekdays stay as they are. On Saturdays the weekly report is also built and emailed to you marked "TRIAL".
- Compare each week: statuses identical to the daily report, no important story missing, arrival time, size, cost.
- Late January brings the main earnings week, a good stress test.
- Practise the switch and the way back once, in preview mode without email.

### Phase 7 — Cutover *(proposed 6 February)*
**Go only if** the last two trials needed no manual help, statuses matched every day, no collection gap is unexplained, the watchdog was tested, and you say yes.
1. On Friday 5 February, before the US close: set `REPORT_CADENCE` to `weekly`.
2. Saturday: check arrival, content and the ledger.
3. Monday to Wednesday: check that the silent runs save their data.
4. Make a new release from `main`, so no older release can overwrite it.

### Phase 8 — Clean-up *(after four good weeks)*
Update the documentation and `CLAUDE.md`. Remove dead code: the old alerter, `src/main.py`, unused template parts, the unused chart. The daily path goes after eight weeks, only with your OK.

### Rollback

| Situation | Action | Effect |
|---|---|---|
| Weekly report is wrong or late | Set `REPORT_CADENCE` back to `daily` | The next scheduled run sends the daily brief, with current data |
| A code fault in the shared part | Undo the merge | The daily code returns. The new records are extra files it ignores |
| A Phase 0 repair misbehaves | Undo that one change | Each repair is separate |
| Saved data is damaged | Restore the last good version | Every run is a commit |

**Agreed in advance: go back at once if** two weekly reports in a row miss Sunday noon, or a status in the report differs from the saved one.

---

## 10. Risks

| Risk | Likelihood | Effect | Protection |
|---|---|---|---|
| Scheduler delays push the report to the afternoon | High | Medium | Friday-night start, spare attempts, outside timer as next step |
| Another silent outage | Medium | High: a full week lost | F1, watchdog in its own workflow, "covers two weeks" rule |
| Repairs move signals and look like market news | High | Medium | Before/after per repair; the first weekly report says which changes are corrections |
| Silent weekdays hide faults longer | Medium | Medium | Coverage line, health alert after two missed days |
| The weekly text misses an important story | Medium | High | Three trials compared with 18 daily briefs; dated news list; themes checked against signal changes |
| Alerts are too many or too few | Medium | Medium | Limits replayed on past data; at most one a day; review after eight weeks |
| Code changes break the live daily report | Low | High | Switch defaults to "daily"; reference run must stay identical |
| An older release is deployed over the new code | Low | High | New release after the merge; documented rule |
| Sources change during the migration | Medium | Medium | Separate from the migration; shows in the coverage line |
| Two code paths drift apart | Medium | Medium | Shared collection and rules; the daily path is removed after eight weeks |

---

## 11. Test baseline

Run on a separate copy of the repo with Python 3.12, no network and no keys, before anything else.

**1,445 passed, 42 failed, 1 file cannot be loaded** (3 subtests passed). It takes 176 seconds one after the other, or 47 seconds in two parallel groups; the failures are identical both ways. `CHANGES.md` mentions 1,382 passing and a known failing set, but never lists it. This list is now the reference.

| Failures | Reason | Tests |
|---|---|---|
| 31 | The test expects older behaviour | `test_v3_6_0_llm_research.py` (20: `TestSanityCheckTypicalContext` 8, `TestSanityCheckShares` 7, `TestStateFileUpdate` 4, `TestWorkflowFile` 1); `test_v3_7_0_triangulation.py` (9: `TestSynthesizePaths` 4, `TestSynthesizeSharePaths` 2, `TestDisplayLayerMultiplier` 2, `TestProvenanceWrites` 1); `test_v3_7_1_floor_synthesis.py` (1); `test_v3_4_4_adr_and_rendering.py` (1: `test_adr_card_builder_exists`) |
| 8 | The test reads live state that has moved on | `test_indicator_evidence.py` (2: `TestBootstrapFile`); `test_v3_4_4_adr_and_rendering.py` (3: `TestADRBootstrapState`); `test_v3_4_4_competitor.py` (3: `TestCompetitorBootstrapState`) |
| 3 | The test depends on today's date | `test_v3_47_0_scenarios_and_gate.py::test_months_derived_from_window_not_zero`; `test_v3_5_0_event_dedup.py::TestIngestAndEvaluateDedup::test_divergence_detected_on_contradicting_echo`; `test_v3_4_7_lab_blogs_and_curl_cffi.py::TestFetchOrchestrator::test_records_diagnostics_per_blog` |
| 1 file | Imports a function that no longer exists | `test_v3_4_0_dhcr.py` |

A plain `pytest` stops at the file that cannot be loaded; use `pytest --continue-on-collection-errors`. The suite writes into the live `state/` folder, so run it on a copy until Phase 1 is done. No workflow runs the tests today.

---

## 12. Corrections and open points

**Compared with the earlier skim**

| Earlier note | What the code says |
|---|---|
| Alert after 3 runs without an LPDDR price direction | The limit is 75 runs since v3.41.8 (`src/data/news.py:2126`). A separate alert uses 5 failed runs (R7). |
| News window of 36 hours | Correct, but the Google search has its own two-day limit (C2). |
| Phase flip needs two consecutive runs and five days | Correct, but two runs on the same day count (R1). |
| Keep immediate alerts | None are running today (6.11). |
| Schedules, 36-hour spot rule, sent-today guards, state saved to the repo | Confirmed. |

**Not verified**

- Delay of a job scheduled for Friday 22:17 UTC. Only the morning slots could be measured; the trials will show it.
- Micron in the alert replay, because Yahoo Finance is blocked in the coding environment.
- Real invoices. Costs are estimates from prompt sizes.
- How the email looks in your mail app. Phase 5 and the trials cover this.
- The cause of the SEC refusals (F14) is probable, not proven.
- One of the three date-dependent test failures (lab blogs) was classified from the code, not by moving the clock.
