# Weekly report plan

*Status 2 January 2027: both trials are done. The second one came by itself on Friday evening, 1 January: started at 22:15 UTC, sent 19 minutes later, $0.29. What it showed is repaired and on `main` since 2 January (v3.52.0, step 5). The silent test of the cheaper news steps is over: no status differs (step 2). **You approved the switch on 2 January.** It is prepared on a branch of its own and takes place on Friday 8 January, after the last daily report (step 6). Until then the daily report runs as before. Since 1 January both reports also have the parabola mode of the circuit breaker (v3.50.0 and v3.51.0, made in another session). It is asleep as long as SK Hynix has not quadrupled within six months. All line numbers refer to `main` at `1a8d299` (v3.47.0). Your answers set the frame: cost comes first, one weekly run, no alerts, research twice a year, no compromise on the assessment, the familiar look, and nothing in the email that no longer helps.*

**Contents:** 1 Summary · 2 Decisions · 3 Where the money goes · 4 Core elements to change · 5 What you lose, what stays · 6 Weekly or daily: one setting · 7 Why the report comes late, and the fix · 8 What happened in October · 9 Faults to repair · 10 Audit of every daily assumption · 11 How the weekly run works · 12 The weekly report · 13 Steps, tests, switch, way back · 14 Risks · 15 Test baseline · 16 Corrections and open points

---

## 1. Summary

**Goal.** Bring the running cost down to about one fifth by replacing the daily report with one weekly report, without losing the data that matters. Going back to daily must stay possible.

| Setup | Cost per month | Compared with today |
|---|---|---|
| Today: daily report, research every quarter | about $15 | |
| Weekly schedule only, nothing else changed | about $6 | 39% |
| **This plan**, same AI models as today | about $3.40 | 23% |
| **The same, with research calls at half price** (from April) | about $2.70 | 18%, less than 1/5 |
| Optional: newer small model, only for sorting headlines | about $2.40 | 16%, about 1/6 |
| Daily again one day, all savings and the short page kept | about $4.70 | 31% |

*Estimates from run logs at the list prices of 27 December 2026, before tax. Research is counted at every six months, except in the first line. I count with 37 cents for a report. The complete builds with real news cost 25 to 30 cents, and since 2 January about 34 cents: every text gets a third look for 8 cents (section 11.1, step 8). Before that, the lines above said $3.20, $2.50 and $2.20. The last line is without it.*

The schedule alone is not enough. The rest comes from not paying for text nobody uses and for questions already answered. The models and rules that judge the signals stay the same (section 3.3).

**What changes, in short**

1. One paid run a week, ready early on Saturday, after the US Friday close.
2. "Last 36 hours", "today" and "yesterday" become one rule: *since the last report that was sent*.
3. Rules that count runs count trading days instead. The week's closes are replayed from price history.
4. The news steps, which today cost more than writing the report, become at least 80% cheaper.
5. Research runs on 1 April and 1 October.
6. Contract growth is measured with the contract price of every month. It no longer rests on TrendForce's quarterly forecasts (section 11.5).
7. "Analyst sentiment" replaces the EPS signal. It never forgets a step of an analyst house, and the end of a boom is called weeks earlier (section 11.6).
8. One setting switches between weekly and daily.
9. The email keeps its look and becomes short: about 14 phone screens instead of 81. Every signal still says what we look for, where we stand and what is new. All graphs stay. The bear, base and bull cases and everything on the US listing are gone (section 12).

**What you lose:** mostly speed. A signal change reaches you after 2.6 days on average, 5 at most (section 5).

**Timing.** You asked for the change within two weeks. The first trial email, for the week to 25 December, went out on 28 December. The second one came by itself on 1 January. With your yes of 2 January, the daily report ends on Friday 8 January, and the first weekly report instead of it comes on **Saturday 9 January 2027**.

**Step 1 is live.** The research round of 1 January, about $10.50, no longer runs. The next one is on 1 April 2027.

---

## 2. Decisions

**Settled by your answers:** step 1 is live · the silent test of step 2 is done, and the leaner news steps stay with the weekly report (step 2) · the weekly report is built · cost first · the email keeps its look and becomes short · no bear, base and bull case · nothing on the US listing · 1D, S&P 500, Nasdaq 100 and SOX in the price table · three short texts for every signal · all graphs every week · contract growth by the month, with your limits · one signal for analyst sentiment, with a memory, early and led by Morgan Stanley and Goldman Sachs · an earlier call at the peak · the trials may run, and the change is made within two weeks · until then the report runs as it is, only faults are repaired · after the switch come the cycle as a whole and the link between the call and the tape alarm (section 11.8) · the peak at the end of Phase 4 · everything weekly · no alerts · research every six months · faults get repaired · report early in the morning · a way back to daily.

**Settled with your yes of 2 January** ("go as per plan"), all as recommended:

| # | Question | Decision | The other way would have meant |
|---|---|---|---|
| 2 | Keep today's AI models everywhere? | Yes. In a test, a cheaper model gave other answers on four signals | The newer small model, only for sorting headlines, saves about $0.30 a month more |
| 3 | Keep the weekday saver? One or two minutes a day, no email, no paid proxy. It is free, except for about a cent when Mirae Asset has a new note, which the report would otherwise pay on Saturday. It stores the DRAM spot price, the headlines of the direct news feeds and the notes of Mirae Asset, whose page is closed to visitors from abroad at the weekend (section 10.6) | Yes | About four of five DRAM prices are lost for good, because the page shows only the latest one. So is about a tenth of the useful news, and Mirae's notes would be missing in every report |
| 4 | Report on Saturday, covering Friday close to Friday close? | Yes | Another day is a small change |
| 5 | The switch on Friday 8 January: daily report off, weekly report on, to everybody who gets the daily one today | **Yes** | Each week later costs about $2.30 more: six daily reports instead of one weekly |
| 6 | Repair the faults of section 9 in the daily report as well? | No. The weekly report has these repairs, and the daily one ends with the switch. The one you would notice: from 31 December the daily card of the HBM captive ratio shows AI sales of $49B instead of $121B (F33). Its status does not change. And its DRAM matrix goes on with the forecast of 31 March, so it says "Partially fired" where the weekly report says "Fired". The same holds for its analyst signal (F35). It also gets no notes of Mirae Asset, because its overnight job runs outside the opening hours | I bring them over one by one, and those marked ◆ only after a before/after for you |

**Defaults I will apply unless you object**

- Section 12.2 lists what was cut or changed in the email. Each point can be undone.
- A phase change needs two different trading days, in both directions. Today entering Phase 5 needs two runs, which can fall on the same day, and leaving it needs one.
- Repairs that can move a signal come with a before/after for you before they go live. For the weekly report the trials show it: every status that differs from the daily report, with the reason.
- If the writing step fails, the report is held and retried. It is never sent half-empty.
- The old daily path stays untouched for eight weeks after the switch, as the way back.

**Optional**

- *Private repo again:* possible, see section 8.

---

## 3. Where the money goes

### 3.1 Today, step by step

| Step | Per run | Per month | Why so much | Where |
|---|---|---|---|---|
| Research, two jobs (large model, full price) | $10.50 a round | $3.50 | 21 web-search questions per quarter, with no limit on the number of searches | `src/data/context_length_llm_research.py:671–679`, `src/data/inference_arch_llm_research.py:275–280` |
| Writing the report (large model, already half price) | $0.130 | $3.37 | 52,000 tokens in, 7,000 out, six days a week | `src/analysis/llm_summarizer.py:2462–2474` |
| News: sort and tag (full price) | $0.099 | $2.57 | The answer repeats title, link, source and summary of every item. It hit its length limit in 26 of 36 runs | `src/analysis/llm_summarizer.py:855–907`, `:1026–1040` |
| News: relevance score (full price) | $0.092 | $2.39 | Ten headlines per call, so the same instructions are paid about 23 times a run. Every headline gets a written reason, also those that are dropped | `src/data/news.py:1006–1089` |
| 25 signal checks (already half price) | $0.084 | $2.19 | 86% of the checks had no new news or document | `src/analysis/signal_reasoner.py:683–692` |
| News: events (full price) | $0.025 | $0.64 | | `src/analysis/news_event_extractor.py:300–306` |
| Documents: calls and broker notes | $0.012 | $0.30 | | `src/analysis/digester.py:521–533` |
| **Total** | **$0.44** plus research | **about $15** | | |

**A second, smaller bill: the paid proxy.** The overnight job loads 17 or 18 Yahoo pages through it every night, about 0.5 GB a month before compression. At the provider's list price of $8 per GB that is at most $4 a month, probably less. Most of it is avoidable: the job lacks the key it needs to look up which companies reported recently, so it checks all of them every time (`.github/workflows/deep_tier.yml:218–231`, `src/data/transcript_sources.py:279–292`).

**GitHub's run time** is free while the repo is public.

### 3.2 The savings

| # | Change | Saves per month | What it takes |
|---|---|---|---|
| K1 | One paid run a week instead of six | $7.42 | Sections 4 and 10 |
| K2 | Research every six months | $1.75 | Live since 27 December. Two schedule lines, and the "ran recently" guard raised from 60 to 150 days |
| K3 | Leaner news steps at half price | $2.00 | 50 headlines per question instead of ten. The answer is a number and a score; only kept headlines get a one-line note. The AI no longer copies titles and links, the program fills them in. All steps use the half-price batch service |
| K4 | No question without news | $0.15 | If no article and no document of the period concerns a signal, its question is not asked. Status and last assessment stay |
| K5 | Research calls at half price | about $0.70 | Same questions, same model, longer wait. The search fees are not discounted. Before the April round |
| K6 | Finnhub key in the documents step | part of the proxy bill | One line |
| K8 | Short page | about $0.45 | The writing step gets about 10,000 tokens of material instead of 62,000 and writes about 2,300 instead of 12,000 |
| K7 | Cost meter and cap | keeps it that way | Section 3.4 |

K1 to K5 and K8 add up: $14.96 today, about $2.50 after all six, and $2.70 with the third look at the texts.

K3 and K4 are worth more while the report is still daily, about $4.40 and $1.40 a month. That is why they come before the weekly switch.

### 3.3 What this means for quality

**Unchanged:** the signals, their questions and fixed rules, and the models that judge the signals, read the documents and write the report. Only the signal on the US listing is gone. Of the other 24, six follow from figures alone; there code decides, and the AI is no longer asked. One task is new: the large model, which writes the report, also decides every change the small one proposes.

**The short page changes no status.** Every status, date and figure is fixed before the first sentence is written. Shorter is only what is printed.

**Wider than today:** the evidence. Each question sees up to 40 articles and 20 documents instead of 20 and 10, every one with its date, and also the memory stories that the daily filter throws away unread (F23).

| Change | Effect on the assessment |
|---|---|
| Half price for work that can wait | None. Same model, same question. Most answers arrive within an hour; the service allows itself up to 24 |
| No more copying of titles and links | None for the report. Today's way even loses content: in 26 of 36 runs the answer hit its length limit, and in 20 of those no analyst move from the news reached the writer |
| No written reason for rejected headlines | None for the report. Only the score remains, so checking the filter afterwards gets harder |
| 50 headlines per question instead of ten | Possible: less care per headline. Compared side by side in step 2 before it counts |
| The one-line note for a kept headline comes from the sorting step | Possible: the words in this note help decide which headlines reach which signal question (`src/analysis/signal_reasoner.py:123–127`). Compared side by side in step 2 before it counts |
| No question without news | None. 86% of the daily checks had nothing new, and in 665 past questions a repeated one always got the same status |
| The large model decides every change | More careful than today. The small model reads and proposes. The large one must copy the words that prove the change, and code looks them up in the article. Two readings by the small model were not enough: in the second preview both made the same mistake (step 5). Up to one cent per proposed change |
| Every sentence is read a second time | More careful than today. The large model names each claim and copies the words that prove it from the articles the sentence rests on. Code cuts a claim without proof, a figure, name or office that no such article gives, and the call of an analyst without the name of the firm. It takes the place of a second version of the whole text, so it costs no more |
| Weekly instead of daily | You hear about changes later, see section 5 |
| Research every six months | The figures are up to six months old instead of three |

**Example: sorting one article of 26 December, "SK hynix to invest $10 billion in AI and semiconductors as memory demand surges"**

| | What the AI writes back | Length |
|---|---|---|
| Today | The title, a web address of about 260 random characters, the source, a one-line note, the signal names | about 230 tokens, two thirds of them copied |
| After | `17`, the signal names, the one-line note | about 45 tokens |

The program knows that 17 is this article and adds title and link. The line in the report stays the same.

**A cheaper model was tested and is not used for judging.** On 27 December the newer small model got real past inputs, in the coding environment and without using your account:

| Task | Result | Consequence |
|---|---|---|
| 400 headlines: 118 that past reports used as evidence, 282 that were rejected | None of the 118 was lost. It would also keep 130 of the rejected ones, or 82 with a cut-off one point higher | Good enough for sorting. Optional, saves about $0.30 a month |
| 38 signal questions | 32 answers the same, 6 different, in four signals. Three signals would have dropped from "Fired" to "Partially fired" on the same facts | Not used. It would have saved about $0.25 a month |

The fourth signal exposed an old error in the live report (F21).

**A forced change can still come.** The provider may retire today's small model; the earliest date it named, 15 October 2026, has passed. The 38 questions and 400 headlines are kept as a test set. A new model only judges signals once every difference is explained.

### 3.4 How we will know it works

- **Cost meter.** Every AI answer reports its real token count, but only two places in the daily code look at it. The weekly run adds them up, saves them in `state/weekly/cost.jsonl` and prints one line at the end of the report, for example "AI cost: this report $0.30, weekly reports of the last 30 days $1.30".
- **Caps.** $1 for one run, $2 for all tries at one report. A run that reaches its cap stops. Once a report has used up its money, an issue is opened instead of another try.
- **Check after four reports.** The meter is compared with the real bill.
- **Worth doing yourself:** set a monthly limit on the AI provider's billing page.

### 3.5 What I cannot see

Invoices. The estimates come from logs and prompt sizes. With other assumptions about text length, today's figure moves between $14.50 and $15.60 and the target barely moves. If the real bill is clearly higher than about $15 a month, something else is using the same account.

---

## 4. Core elements to change

| # | Element | Today | Weekly | Where |
|---|---|---|---|---|
| 1 | Start | Six runs a week, planned for 06:33 UTC, starting hours late | One run, first start after Friday 22:00 UTC, retried until Monday | `deep_tier.yml:99–101`, `fast_tier.yml:97–99` · rows W1–W4 |
| 2 | Time window | News 36 hours; Google searches, documents and earnings two days; Korean filings three days; change list 24 hours | One rule for all: since the last report that was sent | `src/data/news.py:189`, `:462`, `src/fast_tier.py:508`, `src/config.py:2950`, `src/data/dart.py:60`, `src/state.py:182–215` · rows C1–C18 |
| 3 | Counting | "Two runs in a row", "five runs" | Trading days, replayed from price history | `src/analysis/phase_detector.py:455–491`, `src/data/prices.py:669–683`, `src/analysis/tape_circuit_breaker.py:480–490` · rows R1–R11, S1–S5 |
| 4 | Comparison | The saved state of the last run | The last report that was sent | `src/fast_tier.py:173–195` · rows G6–G8, C6 |
| 5 | "Already done?" checks | Once per calendar day | Once per report week | `fast_tier.yml:209–231`, `deep_tier.yml:153–173` · rows G1–G4 |
| 6 | News steps | Ten headlines per call, full price, long answers | 50 per call, half price, short answers, each story once | K3 · rows L1–L7 |
| 7 | 25 signal checks | Every question is asked again in every run | Same questions and model; a signal without news keeps its status, a change needs the large model and a quote | K4 |
| 8 | Text and layout | "Today", "yesterday", new-event labels | The same look, short and worded for the week: what moved, from what to what, with dates | Rows P1–P12, E1–E12, H1–H5 |
| 9 | Research | Every quarter | 1 April and 1 October | `context_length_research.yml:36`, `inference_arch_research.yml:37` · row W8 |
| 10 | Switch | None | `REPORT_CADENCE`: `weekly` or `daily` | Section 6 |
| 11 | Safety | A blocked run looks successful; the email goes out before the state is saved | A missing report shows as a failure; save first, then send; cost meter | F1, F11, K7 |

---

## 5. What you lose, what stays

| | With the weekly report | Basis |
|---|---|---|
| **Speed** | A signal change reaches you after 2.6 days on average, 5 at most | 65 past changes, May to December |
| **Moves that reverse within the week** | There were 6, against 33 that lasted. Four of the six were relative strength, which is computed from prices and still shown. The other two: a one-day forward P/E flicker and a false layoffs alarm | 27 comparable weeks |
| **Stock prices** | Nothing lost: every close of the week is available afterwards | Price history |
| **DRAM spot price** | Nothing lost with the weekday saver. Without it there is one price a week; in 3 of 30 past weeks the price matrix would have shown another column | The page shows only the latest price |
| **News** | Most of the week is covered. 123 of 145 news events came from Google searches, which can look back a full week. The direct feeds hold only about two days; the saver covers them | Mid-November to 26 December |
| **Length of the email** | About 2,600 words instead of 11,000. Every story stands once, and every signal has three short texts instead of long paragraphs. Gmail cuts emails off at 102 KB; the daily one has 176 KB, the weekly one about 40 KB | Email of 26 December, both samples |
| **Quiet days** | No loss. 86% of the daily signal checks had nothing new to judge | 36 runs |
| **Bear, base and bull case** | Gone, as you asked. The chart says how old the decline is, how long one typically lasts and what ends it | |
| **US listing** | Gone, as you asked: its signal, its card, three searches and five SEC feeds | |

**What gets better:** each story appears once instead of up to six times, and weekend news is no longer lost on Mondays.

Simply muting the weekday emails would not work. With today's 36-hour window, a Saturday run catches only 9–21% of the week's relevant news.

---

## 6. Weekly or daily: one setting

`REPORT_CADENCE` is a GitHub repository setting with the values `weekly` and `daily` (Settings → Secrets and variables → Actions → Variables). You can change it in the browser, also on a phone, without touching code. It applies from the next start.

- **`daily` is the report you know.** For eight weeks after the switch the old daily path stays as it is, and this value brings it back. Its two jobs only got one more condition: no scheduled start while the setting says `weekly`.
- **No gaps when you switch back.** Every weekly report writes its statuses, tape alarm, phase and relative strength into the four files the daily report starts from. Tested without network: after a weekly report, the complete daily report started from all 24 statuses the two share. It wrote its three cases anew; its signal on the US listing stays as the last daily report left it. The best moment is right after a weekly report, because the daily one looks back only 36 hours for news.
- **Later.** The new code works out its dates in one small module that already knows both rhythms. Before the old path goes, the new one gets its own daily mode: wording, limits, tests.
- **Cost of going daily again:** about $5.70 a month for the reports plus the research, once the leaner steps are used there too, and about $3.60 with the short page. Today the reports alone cost about $11.50.

---

## 7. Why the report comes late, and the fix

The first job of the day is planned for 06:33 UTC. When it really started:

| Period | First start, middle value (UTC) | Range |
|---|---|---|
| 1–26 August | 07:44 | 07:06–10:11 |
| September | 11:54 | 10:48–14:17 |
| October | 12:57 | 11:02–15:51 |
| November | 15:44 | 13:23–19:36 |
| 7–15 December | 23:17 | 18:54–02:30 the next day |
| 21–26 December | 14:12 | 13:34–15:55 |

GitHub starts timed jobs when it has room, not at the planned minute. The jump began on 27 August, while the repo was still private. It is not a result of going public, and nothing in the code causes it.

**Fix: do not rely on one start time.** The weekly job gets 24 timers, one for each hour of the day. Each start only looks at the clock and at the list of sent reports. Too early or already sent: it stops within seconds, without AI and without cost. The first one that really starts after Friday 22:00 UTC, when the US market has closed, does the work.

Replayed with the delays of the last six weeks, the work would have started 30 minutes after 22:00 UTC in the middle case and about an hour after it at worst. A single Friday-night start would have come 10 hours late, and 21.5 at worst. The work itself takes 20 to 60 minutes, so the report should be waiting when you get up on Saturday.

**What the start-time test showed on its first day.** It runs with one timer for all hours, as I had first planned for the report, and that is not enough: GitHub started it twice in 13 hours. It keeps only one start of a timer waiting, and what falls due meanwhile is lost. With such a timer the work would have begun 2 to 7.5 hours after the close on the last six Fridays, and up to 15 hours after 22:00 UTC on other evenings. Separate timers hold: the daily jobs have three each, and all three started on 198 of 199 job days since September, however late.

**What the 24 timers showed in their first days on `main`** (29 December to 2 January): 107 starts in 104 hours. In the middle case 50 minutes lie between two of them. The longest gaps, about three hours, all fall between 03:30 and 07:15 UTC. After 22:00 UTC the first start came at 22:13, 22:05, 22:40 and, on the Friday that counted, 22:15. So GitHub does treat them as 24 timers, and no outside timer is needed. The test with one timer for all hours started every four to nine hours in the same days.

The old daily path keeps its present start times. The new path's own daily mode (section 6) would use the same timers; the first start after 04:00 UTC does the work.

---

## 8. What happened in October

- **The block.** From 8 October to 13 November the jobs did start every day, but each main run stopped itself. It saw an earlier run, #787 from 7 October, as still active and stepped aside "to avoid duplicate email". GitHub showed all these runs as successful. 32 publishing days had no report.
- **The restart.** On 14 November at 16:56 UTC the repository settings changed, which fits the move to public. The next two runs were still blocked. Then the stuck run disappeared from GitHub's list, and the run at 17:51 UTC sent a report. So the move most likely cleared the stuck run, and that is why it worked again.
- **The limit.** The billing page is not visible from here. This repo used about 535 minutes in October; GitHub gives private repos 2,000 free minutes a month, shared across one account. A limit may well have frozen run #787. It did not stop the later runs, because those ran.

**Repaired on 27 December.** The check that blocked five weeks of reports (`fast_tier.yml:239–307`) could have done so again, in a public repo too. It now ignores runs that have been active for more than two hours, and a manual start always goes through.

**Private again?** Possible after the switch. The plan needs about 1,000 of the 2,000 free minutes a month, most of them for the 24 starts a day. It works the same either way.

---

## 9. Faults to repair

All of these are in the daily report today, except F1, which is repaired. **The weekly report is built without them.** Repairs marked ◆ can move a signal, and the trials show you each such difference. The steps are those of section 13. F23 to F35 came to light while building.

| # | Fault | Evidence | Repair | Step |
|---|---|---|---|---|
| F1 | **One frozen run can block every report** (section 8). Manual starts are blocked too, although the log text says they are not (`.github/workflows/fast_tier.yml:239–307`, `:335`) | 32 lost publishing days, no warning | Ignore runs older than two hours; let manual starts through | 1, live |
| F2 | ◆ **Analyst revisions are counted again every day, and the rule meant to act on the total never works.** Each run adds one more point for the same monthly reading (`src/analysis/signal_scoring.py:444–481`). The rule looks for field names the score does not contain (`src/analysis/computed_verdicts.py:82`), and its test uses the same wrong names | 210 of 301 stored entries are repeats. Micron stands at −21 against a limit of −15, all from one December reading. Since 21 December the email shows Micron as "FIRED" in section 5b and "Partially fired" in the signal table | **In this order:** one entry per ticker, month and direction; clean the stored repeats; then repair the rule. The other way round, the signal would fire falsely | 3 |
| F3 | ◆ **Contract-price extraction crashes.** Two built-in press releases lack a date field (`src/fast_tier.py:2027–2059`) | 35 of 36 runs. Last contract signal: 8 August. The forecast in use dates from 31 March and says +57.5% a quarter. The one of 27 November says +10–15% for the fourth quarter and +3–8% for the first of 2027. With it, today's spot price gives "Fired" instead of "Partially fired" | The weekly report needs no forecasts any more: growth is measured every month (section 11.5). The daily report keeps the fault until the switch | 3 |
| F4 | ◆ **The per-signal step never sees the previous status.** It reads field names that are not in the saved file (`src/fast_tier.py:929–932`) | "Unknown" in all 4,151 verdicts | Read the right fields; compare a few days before and after | 3 |
| F5 | ◆ **October capex calls never reached the capex ledger.** Documents are read for two days only (`src/fast_tier.py:508`), and the outage covered those days | The documents exist in `state/digests/`. The ledger still shows 7 August for Microsoft and Meta, 11 August for Amazon, 22 July for Alphabet. In October Microsoft lowered its plan from $175B to $170B and Amazon kept $220B. The signal "cloud spending levelling off" may therefore go from "Partially fired" to "Fired". SK Hynix's results of 28 October were never read either, so "profit miss, outlook kept" still rests on those of 29 July. It would stay on: the beat was about 8%, and the rule asks for 10% | Re-read the stored documents once; then read "since the last report" | 3 |
| F6 | ◆ **The evidence store and the report disagree on two signals.** The store is written before the fixed rules run (`src/fast_tier.py:1076`, rules at `:1111` and `:1312`) | 26 December: competitor "Partially fired" in the store, "Fired" in the report; DRAM price "Not fired" and "Partially fired" | Apply all rules first, then save once | 3 |
| F7 | **DRAM forecasts for 2027 cannot be recorded.** The prompt allows only the four quarters of 2026 (`src/analysis/llm_summarizer.py:3261`) | Read in code; hidden by F3 today, and it matters from January on | Gone in the weekly report, which uses no forecasts (section 11.5) | 3 |
| F8 | **The event calendar is empty.** The hand-kept list ends on 24 September (`src/config.py:2432–2536`) | "0 upcoming events" in all 36 runs | Fill 2027; take earnings dates from Finnhub, which the code now discards (`src/data/finnhub.py:97–121`) | 4 |
| F9 | **The cycle chart draws Phase 5 wrongly.** The base-case line runs backwards, from today to a "peak" dot in June drawn at today's price (`src/analysis/chart_generator.py:424–440`, `:534–551`) | Confirmed by rendering it from the saved state | Redraw it: Phase 5 begins at the highest close, and the dot stands on the border | 4 |
| F10 | **News sorting is cut off.** The answer hits its length limit | 26 of 36 runs | Solved by the leaner step (K3) | 2 |
| F11 | **The email goes out before the state is saved** (`fast_tier.yml:380`, `:468–482`). If saving fails, the next run sends again | Read in code | Save "sending" first, then send, then save "sent" | 3 |
| F12 | **Prices can be read while US markets are open.** The code does not check | 34 of 180 runs fell in US trading hours, 11 of 14 in November. On 22 December the email gave Applied Materials −7.4% in the middle of trading; the close was −5.6%. The email of Saturday 25 July showed the US closes of Thursday without saying so | Closing prices only | 3 |
| F13 | **Forward P/E values arrive but get lost.** The code looks them up by ticker in a list kept by company name (`src/fast_tier.py:592–595`). The signal stays "Fired" from memory | All 36 runs. The values are in the run logs, and with them the status is "Fired" as well | Look them up by name | 4 |
| F14 | **SEC filing feeds are refused since 8 August, and nobody noticed.** The repair of another feed on that day (v3.46.1) also sent the SEC requests through a general helper, without the contact line the SEC asks for (`src/data/news.py:182–186`, `:356`). The planned stand-in for Micron's share sales was written but never connected (`src/data/finnhub.py:82`). The table of sources shows only the state of the day, so "FAIL" looked the same in December as on the first day | On 1 August all six still answered. After the change they failed in all 36 runs looked at. Even a working feed gave only titles, without seller or amount, so the rule "more than $1M" could not be checked | The weekly report reads Micron's share sales from Finnhub, with name, day and amount. It shows since when a source fails, and names every source that brought nothing in four reports in a row | 3, built |
| F15 | **Placeholders crowd out documents.** Each run writes "nothing new" files per company (`src/analysis/digester.py:1051–1094`) | 13 of the last 14 documents | Keep only the newest per company | 3 |
| F16 | **Base and bull scenarios show 0%.** The price (−58.9% from the high) is already below their expected lows (−57.5% and −50%) | 26 December | The weekly report has no cases any more. Only the daily one still shows this | 4 |
| F17 | Smaller items: LPDDR contract history is never saved (`fast_tier.yml:448`); ties between competitor figures are broken at random (`src/analysis/competitor_aggregator.py:200`, `:205`) ◆; no Korean holiday calendar (`src/data/prices.py:146–167`); a failed overnight job is silent; wrong dates in the text | LPDDR file absent from `data/`; 25 December prices flagged stale because Korea was closed; the source table shows the stock prices as empty although they arrived; Micron's results of 17 December dated the 21st, SK Hynix's of 29 July dated 27 August | One small fix each | 3 |
| F18 | **Reports arrive hours late** (section 7) | 9.4 hours in the middle case since mid-November, 20.7 at worst | 24 timers, one per hour, because GitHub started a single hourly one only twice in 13 hours | 1 test (running), 3 built |
| F19 | **The documents step lacks the Finnhub key** and therefore loads every company through the paid proxy (`deep_tier.yml:218–231`) | Key missing in 35 of 35 logs; 17 or 18 pages a night | Add the key | 2 |
| F20 | **The warning for missing earnings transcripts never runs.** Its code landed inside a description text (`src/data/transcript_sources.py:1455–1475`), and its test only checks that the words are in the file | In none of 72 logs | Move it into the code; test it with a missing transcript | 3 |
| F21 | ◆ **"Demand destruction" shows a wrong status since 12 August.** It fell from "Fired" to "Partially fired" that day. `CHANGES.md` (v3.47.0) calls this an error, and a check now blocks new ones (`src/analysis/computed_verdicts.py:184`), but the old status was never put back | "Partially fired" in every report since; no reversal is on file. IDC's forecast of 2 December sees PC shipments down 13.9% and smartphones down 14.0% in 2026, which fits "Fired" | Back to "Fired" in the weekly report. Code sets it, so it does not depend on a reading by the AI. The first weekly report names it as a correction with its first day, 15 April, and not as news | 5 |
| F22 | **A manual start during a running report sends a second email and loses its data.** It works with the saved data from the moment the button was pressed, because the refresh is skipped for manual starts (`src/fast_tier.py:270–274`) | 14 November: run #989 waited for #988, sent another report, then could not save | Always load the newest saved data first | 3 |
| F23 | ◆ **The news filter throws away memory stories that name no company.** A headline is read only if it contains a word from the lists in the settings (`src/data/news.py:990–1000`, `src/config.py:2285–2418`). "DRAM" or "wafer" alone are not enough | About 26 such headlines per run, 2,114 different ones in 155 saved lists. The US export-control law for chips, passed by Congress on 20/21 December, appears in no daily report from 18 to 26 December. On 22 December the report explained the sell-off with "no single-name catalyst in today's feed" | A list of product words lets them through: about 240 more headlines a week, for about one cent | 3 |
| F24 | ◆ **The layoffs check never blocks anything.** It looks for memory terms in the evidence, but that text contains the rule itself, which names them (`src/fast_tier.py:2241–2250`) | Read in code | Check only the answer and the article that decided it | 3 |
| F25 | **A wrong figure for the profit at risk from rivals.** The text of the email gives about 11.5%; its own table adds up to 32.5% | 18 to 26 December | The figure comes from the table, in code | 4 |
| F26 | **An earnings call is ticked off before the AI has read it** (`src/data/transcript_sources.py:1600–1605`). If the AI fails, that call is never read again | Read in code | Tick it off only once it has been read | 3 |
| F27 | ◆ **Broker notes carry the day they were read, not the day they came out** (`src/data/korean_brokers.py:354`, `:503`), and are read again on the following days | 24 of 27 notes were read more than once, up to four times, each time with a new date. That feeds the double counting in F2 | Take the date from the list of notes; read each note once | 3 |
| F28 | **Tier 3 is counted out of five, but it has six signals** (`src/analysis/llm_summarizer.py:280`) | 26 December: "T3: 2/5 fired" above a table with six | Count the list itself | 4 |
| F29 | **The sanity check of the HBM card always reports "0 items" of substitution news.** It reads a field that no code fills (`src/fast_tier.py:673`) | Every report | The weekly card checks the other two signs and leaves this one out | 4 |
| F30 | ◆ **The US-listing card shows wrong facts.** Any later news overwrites the pricing day and the size (`src/analysis/adr_aggregator.py:188–195`). Purchases and sales by Micron's managers count as insider sales at SK Hynix, without the 90-day limit the email names (`:197–203`, `:230–233`). Estimates typed in before the filing still stand beside them | The saved size went from $26.5B to $29B, $93.5B and $26B; $26.5B is right. "Insider sales $17.4M" are a purchase of $3.4M and a sale at Micron of $14.0M | The card and its signal are not part of the weekly report | 4 |
| F31 | ◆ **Korean brokers get the lowest weight.** The price table gives short names ("미래에셋"), the list of weights only knows the full ones (`src/config.py:1516–1535`, `src/analysis/signal_scoring.py:102–127`) | A cut by Mirae Asset counts once instead of three times. In 169 past runs no status would have been different | Translate the short name first | 3 |
| F32 | **The rivals card names other limits than the code uses,** 50% and 70% for Samsung's share of NVIDIA's HBM4 (`src/email_module/template.py:889–890`) instead of 25% and 50% (`src/analysis/competitor_aggregator.py:318–328`). The market shares in it were typed in on 22 May and have not changed since | Read in code and in the saved file | The card shows only the computed profit at risk, its three parts and the limit in use | 4 |
| F33 | ◆ **The AI sales behind the HBM captive ratio lose companies.** The code takes the newest quarter of each cloud company, also when that entry has no yearly figure (`src/analysis/dhcr.py:444–485`). The company then drops out of the sum and of the growth | Google has been missing since 30 June: the email says $97B, right is $121B. Microsoft drops out on 31 December ($49B, +425%), Oracle on 31 March 2027 ($28B, no growth figure). From then on the signal would wrongly say "Partially fired" | The newest quarter that has a yearly figure. All of these are from the first quarter of 2026, and the card says so. The research of April could renew them | 3, built |
| F34 | **Whole pages of Mirae Asset's notes lie in the public repo.** The shared step keeps a copy of every page it reads (`src/data/korean_brokers.py:488–493`), and the overnight job saves the folder with everything else | 28 pages from 18 May to 8 December in `state/cache/broker_html/` | The weekly report stores only the AI's answer, neither the page nor its text. The 28 old pages are still there. They can go with the clean-up of step 7 if you want; older versions of the repo would still hold them | 3, built |
| F35 | ◆ **The analyst signal is blind and forgets.** Its list holds no global house. It drops the old target of a broker after two months, and without an old target a cut does not count. It ignores ratings | Morgan Stanley's cuts of 9 November and Goldman Sachs' of 23 November never counted, nor did eleven cuts of 14 to 52% by Korean brokers between 31 August and 24 November. BNK's step from Buy to Hold on 14 September was in the data, unused. The signal stood at "Partially fired" | A permanent memory and one signal for analyst sentiment (section 11.6) | 5, built |

---

## 10. Audit of every daily assumption

**How the pipeline works today.** An overnight job ("deep tier") reads transcripts and broker notes. The main job ("fast tier") then collects news and prices, judges 25 signals with a small model (*per-signal step*), applies fixed rules in code, writes the brief with a large model (*writing step*), emails it and saves its state to the repo.

**How to read the tables.** References are `file:line` at `1a8d299`. "What breaks" means: if the same code simply ran once a week.

**Coverage.** All 5 workflows and the 41 modules in `src/` that hold time, run or wording logic were read, plus the two research jobs. One retired source does not depend on the rhythm.

### 10.1 Logic that counts runs

The most dangerous group: the code counts how often the job ran, not how much time passed.

| # | Where | What it does now | What breaks | Weekly treatment |
|---|---|---|---|---|
| R1 | `src/analysis/phase_detector.py:455–491`, `src/config.py:2779–2814` | Phase 4→5 needs the conditions in two runs in a row, whatever the gap. Two runs on one day count twice; this happened on 8 August | Confirmation takes a week | Count trading days. The week's closes are replayed one by one; two different days are enough, also within one report |
| R2 | `src/analysis/phase_detector.py:358–390` | Phase 5→4 reverts at once, on one run's closing price | Only Friday's close counts | Same rule as R1 |
| R3 | `src/data/prices.py:669–683` | Relative strength is released after "5 consecutive sessions", but the code adds one per run and stores no date | Release takes five weeks | Recompute the count from price history by date |
| R4 | `src/analysis/tape_circuit_breaker.py:480–490`, `:577–592` | The tape alarm changes level on the last close this run saw. "Since" is the run date | An alarm that came and went midweek is never seen | Replay every session since the last report, in order. Date levels by session |
| R5 | `src/analysis/signal_scoring.py:444–481` | Each run adds a point for the same monthly analyst reading (F2) | Fewer runs, fewer points: Micron would fall from −21 to about −4 with no market reason | One entry per ticker, month and direction |
| R6 | `src/data/news.py:2126` | Warns after 75 runs without an LPDDR price direction | 75 runs become 17 months | Warn after 90 days |
| R7 | `src/analysis/news_event_extractor.py:62–63` | Warns after five failed runs | Five weeks | Note the first failure in the report |
| R8 | `src/state.py:1212–1221`, shown at `src/email_module/template.py:2050–2073` | Keeps the last 12 captive-ratio readings and says "over the last N readings" | Twelve readings become twelve weeks | Keep one per week; twelve are enough for the rule. Say "weeks" |
| R9 | `src/config.py:2953`, `src/fast_tier.py:2046` | At most 10 articles per run are read for prices | 10 a week instead of 60 | 30 per weekly run, newest first, each story once |
| R10 | `src/data/korean_brokers.py:128` | At most 5 broker notes per run | 5 a week instead of up to 30 | 15 per weekly run |
| R11 | `src/analysis/digester.py:1051–1094` | Writes a "nothing new" placeholder per company and run | Still crowds out real documents | Keep the newest per company (F15) |

### 10.2 Logic that counts rows or trading sessions

| # | Where | What it does now | What breaks | Weekly treatment |
|---|---|---|---|---|
| S1 | `src/data/prices.py:467–528` | "1W" is five sessions back, "1M" 21 | In holiday weeks "1W" is not "since the last report" | "1W" counts from the last report, by date; keep the others |
| S2 | `src/data/cycle_matrix.py:358`, `:380–389`, `:733` | The 12-week high and weekly change use the last 12 or 2 *rows* | After a gap the window stretches: it covers 16 weeks right now | Select by date; say so if a week is missing |
| S3 | `src/analysis/llm_summarizer.py:3139–3156`, `src/config.py:2892` | Big movers: 4% or more in the last session | Only Friday would show. Of 23 such SK Hynix days since 29 July, 16 were not a Friday | Check every session since the last report; show the date |
| S4 | `src/data/prices.py:146–167` | The expected Korean session skips weekends only | Holiday weeks look like stale data | Add Korean and US holidays |
| S5 | `src/fast_tier.py:546` | Relative strength is checked on the last close only | A midweek break is missed | Replay with R3 and R4 |

### 10.3 Logic that counts calendar time

| # | Where | What it does now | What breaks | Weekly treatment |
|---|---|---|---|---|
| C1 | `src/data/news.py:189`, `src/fast_tier.py:411–417` | News from the last 36 hours. Already loses weekend news on Mondays | Loses 5½ of 7 days | Since the last sent report, plus 6 hours of overlap; repeats removed by link and title |
| C2 | `src/data/news.py:462` | The Google search itself is limited to two days (`when:2d`) | Raising C1 alone changes nothing here | Set it from the same period |
| C3 | `src/data/news.py:196`, `:757–758`, `:1585–1588` | A spot price older than 36 hours is marked stale and cannot fire a signal | A retry on Sunday or Monday would call Friday's price stale although no newer one exists | Stale only when a newer price should exist (publishing days) |
| C4 | `src/fast_tier.py:508`, `src/state.py:562–600` | Reads documents from the last two days. Already lost calls in October (F5) | Calls from Monday to Wednesday miss the report | Since the last sent report |
| C5 | `src/analysis/digester.py:1043–1049` | A document is stored only in the folder of its first day | Together with C4 it disappears after two days | Track by document; mark when used in a report |
| C6 | `src/state.py:182–215`, `:226–280`, `:372–400` | A 24-hour change log drives banners and the "new today" list | Weekday changes are gone. Simply using 7 days is unsafe: the log drops a second move in the same direction and hides moves that reversed | Compute the week's changes from the last sent report and the replayed sessions |
| C7 | `src/analysis/llm_summarizer.py:520–595`, `src/config.py:2950` | Earnings older than two days may not lead | Monday-to-Thursday results could not lead | "Since the last report" |
| C8 | `src/analysis/phase_detector.py:244–262` | Condition A must hold for 5 days; any failing run resets it | Judged on Fridays only | Keep the 5 days; judge each session in the replay |
| C9 | `src/analysis/signal_scoring.py:338–348`, `:684–688` | "New" analyst actions means the last day | Only Friday would show | "Since the last report" |
| C10 | `src/analysis/signal_scoring.py:397–416` | Price-target changes compare with the target stored before the batch | Two cuts by one broker in a week are both measured against the old target | Process in date order |
| C11 | `src/data/dart.py:60`, `:96`, `src/data/korean_brokers.py:527`, `:589` | Korean filings and broker notes: three days back | Loses four of seven days | Since the last sent report, at least three days |
| C12 | `src/analysis/prose_cache.py:47`, `:121–173` | Each signal's text is rewritten every 7 days | Week-old text could appear as new | Off in weekly mode |
| C13 | `src/analysis/news_event_extractor.py:262`, `:326–345` | Removes duplicates within one day; the event date is the extraction time | The same event counts on several days | Remove duplicates across the week; keep the published date |
| C14 | `src/data/lab_blog_scrapers.py:333–390`, `:550` | Posts with only month and year are dated to the 1st | They almost never pass the window | Left as it is: a post without a day stays out, as today |
| C15 | `src/analysis/signal_reasoner.py:415–418`, `src/config.py:295`, `:377–384` | Rules such as "2 articles in 14 days" or "within 48 hours" go to the model, but article dates do not | The model cannot check them, and it matters more over a week | Pass published dates |
| C16 | `src/fast_tier.py:1570`, `src/config.py:2539–2562` | Events within 90 days | The window is fine; the list is empty (F8) | Refill; order by next week, next month, later |
| C17 | `src/fast_tier.py:2160–2220` | First-party capex guidance is read from today's log only | Loses Monday to Thursday | Since the last sent report |
| C18 | `src/data/transcript_sources.py:140` | Yahoo is asked for a transcript only in the first 7 days after earnings | A call held just after the Saturday run can fall out before the next one | 14 days |

### 10.4 "Once a day" guards and comparisons with the last run

| # | Where | What it does now | What breaks | Weekly treatment |
|---|---|---|---|---|
| G1 | `deep_tier.yml:153–173`, `src/deep_tier.py:99–121` | Stops if it already ran today (UTC date). In December three runs started after midnight and were filed under the next day; on 16 December that day's own run then skipped | The same date trap | Key by report period, not by start date |
| G2 | `fast_tier.yml:209–219`, `src/fast_tier.py:283–291`, `src/state.py:118–154` | Stops if today's brief was sent | A rule like "today is Saturday" could lose a whole week | A list of sent reports by period; send while the period is open, until Monday |
| G3 | `fast_tier.yml:223–231`, `src/fast_tier.py:302–330` | Skips if the overnight job did not run today | One failed document step would cancel the report | Use the latest documents and note the gap |
| G4 | `fast_tier.yml:239–307` | Defers to any earlier active run (F1) | Can silently cost weeks | Two-hour age limit |
| G5 | `src/fast_tier.py:198–257` | Each scheduled run resets the code to `main` before it starts | Weekly code tested from a branch would silently run the code from `main` | Reset only when already on `main` |
| G6 | `src/fast_tier.py:173–195` | One saved snapshot, overwritten each run, is the only "before" | A failed or repeated run would shift the comparison | Every report is saved whole. The next one compares itself with the last one that was sent |
| G7 | `src/analysis/computed_verdicts.py`, applied at `src/fast_tier.py:1041–1051` and `:1366–1376` | The up-only lock (capex) and the reversal rule compare with the last run, before and after writing | Must compare with the last report | Same rules, against the last sent report |
| G8 | `src/fast_tier.py:874–904` | Peak coincidence uses the previous run's statuses | They would be a week old | Compute it after the signal step, with this run's statuses |
| G9 | `src/analysis/signal_reasoner.py:132–157` | Analyst scores are saved *inside* the per-signal step | Fine while that step always runs | Move saving into collection |

### 10.5 Schedules and workflows

| # | Where | What it does now | What breaks | Weekly treatment |
|---|---|---|---|---|
| W1 | `deep_tier.yml:99–101`, `fast_tier.yml:97–99` | Monday to Saturday, three planned starts each | Starts hours late | A new workflow with 24 timers, one per hour (section 7). The old two run only while the setting says `daily` |
| W2 | `fast_tier.yml:76` | Starts after the overnight job, linked by the exact workflow name | Renaming a workflow breaks the link | The new workflow does documents and report in one job; no link needed |
| W3 | `fast_tier.yml:172`, `:375` | A manual start forces a full run *and an email* | A test run would send a report | Manual choices: preview (no email) or send |
| W4 | `fast_tier.yml:130`, `src/config.py:2713` | 55-minute limit; 8-minute wait for the half-price service, then full price | Nothing breaks, but a weekly run can wait longer | Up to an hour per step (20 minutes for documents) and 90 minutes in all, then a direct call. None of the last 72 batches needed the fallback |
| W5 | `fast_tier.yml:448`, `deep_tier.yml:269` | Saves `state/` and `data/dram_*.csv` | LPDDR file is missed (F17) | Add it |
| W6 | `fast_tier.yml:489–494` | Opens an issue only when a step fails | A "successful" skip is silent (F1) | If no report was sent by Sunday noon UTC, the start check opens one issue |
| W7 | `deploy_from_release.yml:147–153` | Copies a release into `main`, except workflows and state; never deletes | An old release would overwrite the weekly code. Workflow changes need a direct commit | Make a new release right after the merge; do not deploy older ones |
| W8 | `context_length_research.yml:36`, `inference_arch_research.yml:37`, guards at `src/data/context_length_llm_research.py:66` and `src/data/inference_arch_llm_research.py:91` | Quarterly, next on 1 January; skipped if the last run is under 60 days old | Nothing depends on the quarter; no code checks the age of the figures | 1 April and 1 October; guard 150 days; correct "bi-monthly" in the first job's name; print the age of the figures in the report |

### 10.6 Collection limits

| # | Where | Limit now | What breaks | Weekly treatment |
|---|---|---|---|---|
| L1 | `src/data/news.py:495` | 15 results for each of about 85 searches | Busy searches overflow | Up to 50 results; duplicates removed before any paid step. In the quiet week before Christmas 8 of the 75 searches reached that limit |
| L2 | `src/data/news.py:1738–1788` | The spot page shows only the latest price | About 4 of 5 prices lost for good | Weekday saver |
| L3 | `src/analysis/llm_summarizer.py:949`, `src/config.py:2606` | 120 items sorted per run, answer often cut off (F10) | A week holds far more | The best 250 of the week, in groups, with short answers |
| L4 | `src/analysis/llm_summarizer.py:1240`, `:1255`, `:1259` | The writer sees 50 news items, 30 analyst actions, 20 price comments | Too few for a week | Merge duplicates, rank, pass about 80 dated items grouped by theme |
| L5 | `src/analysis/signal_reasoner.py:123–127`, `:405–414`, `:419` | 20 articles, 10 documents, 8,000 characters per signal | Tight in earnings weeks | Double all three; the estimate includes it |
| L6 | `src/analysis/news_event_extractor.py:50–51` | 150 items | Not enough | 250 items in two calls |
| L7 | `src/analysis/llm_summarizer.py:2837–2838` | 2–3 headlines per indicator card | Too few for a week | Up to 5, with dates |
| L8 | `src/data/korean_brokers.py` | Mirae Asset's page answers visitors from abroad only on Korean working days from 7:30 to 18:00, that is 22:30 to 9:00 UTC. So the Korean press reports, and our logs show the first refusal on 23 December. The address has not changed | Every start at the weekend finds it closed, and so does the daily overnight job (23:00 to 2:00 in Seoul) | The weekday saver reads the notes in these hours, and the report takes them from there. Only the AI's answer is stored, because the repo is public. A foreign visitor stays a foreign visitor: no detour through Korea |

Google refused some searches in 15 of 36 daily runs; on the worst day 41 of about 85. A weekly run has only one chance, so it spaces the searches out, repeats refused ones at the end and prints what is still missing.

### 10.7 Signals grouped by how they move

| Group | Signals | What a weekly look means |
|---|---|---|
| Prices, every session | Relative strength, forward P/E, DRAM price matrix, spot/contract spread, tape alarm, phase | No loss: closes are replayed, DRAM spot prices come from the saver |
| Contract price, every month | DRAM price matrix, spot/contract spread, contract decline, negative price prints | A gain: today these four rest on forecasts and news. Now they follow the price itself (section 11.5) |
| News and events | Efficiency shock, demand cuts, demand-destruction language, lead times, OEM inventory, long-term contracts, insider sales, layoffs | Judged once, on the whole week's evidence |
| Earnings and quarterly data | Capex parabolic, capex/cash flow, capex plateau, EPS miss, supplier inventory, equipment orders, capex slashed, guidance cuts | No loss once the windows are "since the last report" (C4, C7, C17) |
| Analyst houses | Analyst sentiment, in the daily report "EPS revision flip" with sums over 7 and 30 days | A gain: every step stays on file, and a house counts by where it stands, not by what it did in the last 30 days (section 11.6) |
| Watch items | Captive ratio, competitors | No loss: lookbacks of 30 to 180 calendar days. The US listing is no longer followed |

### 10.8 Prompts

| # | Where | Daily wording or rule | Weekly treatment |
|---|---|---|---|
| P1 | `src/analysis/llm_summarizer.py:1849–1886` | "Daily institutional briefing", "triggers that fired today" | New weekly prompt. The daily one stays for the daily setting |
| P2 | `:1887–1895` | Same-day news only; "covers TODAY" | "Covers the report week"; every item carries its date |
| P3 | `:1899–1911` | Earnings repeats are not news | Keep, measured against the last *report*, and enforced in code by event ID |
| P4 | `:1266`, `:1281`, `:1624–1655` | "Big movers today", "yesterday's brief", "change vs yesterday" | "This week", "last report" |
| P5 | `:1806–1847` | "Transitions, last 24 hours" | The changes of the week, computed in code |
| P6 | `:2024–2069` | Probabilities move per event "today" | Gone together with the cases |
| P7 | `:2131–2143` | Peak month "unchanged vs yesterday"; urgent rules | Gone together with the cases; urgent rules dropped |
| P8 | `:3058–3136` | If the model is down, sends a near-empty report with May figures | Hold and retry |
| P9 | `src/analysis/signal_reasoner.py:237–320` | "Fired today", "prior status (yesterday)" | "This period", "last report"; correct previous status (F4), article dates (C15) |
| P10 | `src/analysis/news_event_extractor.py:186–194`, `src/data/news.py:1016` | "Today's feed", "daily brief" | "This period" |
| P11 | `src/config.py:801–823`, `:864–866`, `:1204–1207`, `:1261` | Indicator text such as "every day", "computed daily" | Keep the rules; move the display wording into the template |
| P12 | `src/config.py:530`, `:785`, `:989`, `:2741–2768` | Fixed 2026 earnings dates and May 2026 baseline figures | Take dates from the calendar; show the age of each baseline |

The internal field `evidence_for_change_vs_yesterday` keeps its name. Many tests and saved files use it, and readers never see it.

### 10.9 Email template and wording

| # | Where | Now | Weekly |
|---|---|---|---|
| E1 | `src/email_module/template.py:223`, `src/fast_tier.py:1702`, `src/email_module/sender.py:49` | "Memory Cycle Daily Brief" in title, subject and plain text | "Memory Cycle Weekly Brief". The subject names the week and how many signals changed |
| E2 | `template.py:135` | Time of the run | Week covered, "prices as of", sources that were not reached |
| E3 | `template.py:247–301` | Banners only for changes in the last 24 hours, at most four | The same boxes for the changes of the week, at most four; the tape alarm stays on top |
| E4 | `template.py:333` | "Position moves day-to-day" | The note says how the phases are placed |
| E5 | `template.py:346` | "Tier indicators — daily status" | "Tier indicators — weekly status" |
| E6 | `template.py:508–577`, `:971`, `:1318` | "NEW TRIGGER EVENT", "No new trigger events today", "No new developments today" | The same labels, worded for the week |
| E7 | `template.py:1639`, `:1692`, `:2016`, `:2072` | "Today's score", "TODAY" | The score at the end of the week, with that of the last report |
| E8 | `template.py:1189–1197`, `src/analysis/adr_aggregator.py:281` | ADR text still "expected June–July 2026" | Gone together with the listing |
| E9 | `template.py:3558–3561` | "New broker actions today" | "New broker actions this week", dated |
| E10 | `template.py:454–471` | Full source table for this run | All sources counted. Named are those that failed, with the day since when, and those silent for four weeks |
| E11 | `template.py:341`, `:2269`, `:2885–2890` | Charts sit inside the email text. The code's own note says Gmail cuts messages above about 102 KB (`chart_generator.py:463–469`); the cycle chart alone is about 170 KB | Five pictures travel with the email. The samples have about 40 KB of text; the program keeps it below 95 KB |
| E12 | `template.py:273–295` | Capex downgrade shown as late-cycle progress when the plateau signal is active | Kept, with its own box |

### 10.10 Charts

| # | Where | Issue | Treatment |
|---|---|---|---|
| H1 | `src/analysis/chart_generator.py:424–440`, `:534–551` | Phase 5 base line runs backwards (F9) | Redrawn with the same five phases. Phase 5 begins at the highest close, and a mark shows the day of the SELL alarm |
| H2 | `:583`, `:755`, `:865`, `:1324` | "TODAY", "current" | "now", with value and date |
| H3 | `:938` | Fixed text "spot peaked early Feb 2026". The growth line has two points in seven months, both from forecasts | The chart stays. Peak and present price are marked from the data. Contract price and growth have a point for every month (section 11.5) |
| H4 | `:997–1007` | The captive-ratio chart keeps no history | Matrix and spectrum bar come every week. The bar is redrawn as a picture, because its words cover each other in the email. The history is kept (R8), and the card says what would move the score, which has been 52 in every saved run |
| H5 | `:61–103`, `src/fast_tier.py:1530` | A one-year chart is drawn but never shown | Not drawn |

### 10.11 Alerts

You do not want any, and none run today: `src/priority_alerter.py` was never connected to a workflow. It is removed in step 7.

### 10.12 Tests that need attention

More than 40 test files contain rhythm wording; most only need a weekly twin.

| Test file | Why |
|---|---|
| `tests/test_v3_8_0_xaxis_worker.py:477–480`, `tests/test_v3_8_0_yaxis_cost_fixes.py:155–165` | Required the quarterly research schedule and the 60-day guard; changed in step 1 |
| `tests/test_v3_45_0_ledger_taxonomy_dedup.py:102–105` | Requires the 7-day transcript window (C18) and checks the transcript warning only as text (F20) |
| `tests/test_trigger_log_24h.py` | 24-hour log; add week-change tests |
| `tests/test_v3_41_5_exec_brief.py:144` | Requires the words "covers TODAY" |
| `tests/test_v3_41_10_cards_and_banners.py` | Banner rule tied to 24 hours |
| `tests/test_v3_41_9_earnings_echo.py` | Two-day earnings rule |
| `tests/test_v3_39_11_source_of_truth.py` | 24-hour log passed to the writer |
| `tests/test_v3_4_11_phase5_detection.py`, `tests/test_v3_43_0_tcb_relstrength_plateau.py`, `tests/test_v3_4_6_2_relative_strength_calendar_fix.py` | Run-counted rules (R1–R4) |
| `tests/test_v3_4_9_cards_restructure_and_workflow.py`, `tests/test_v3_4_4_adr_and_rendering.py` | Require "TODAY" on cards; workflow schedule |
| `tests/test_v3_42_0_tcb_and_truth.py:142` | Invented field names hide F2 |

### 10.13 Documentation

`README.md` and `SETUP.md` still describe weekday runs, old times, a 30-minute alert job and a missing guide. `ROADMAP.md:769–770` calls the 24-hour log the main feedback channel for signal changes; the list of the week's changes takes over that role. On the branch, both files describe the weekly report and its two settings, and `CHANGES.md` has an entry. The rest follows in step 7, with a new entry in `CLAUDE.md`.

### 10.14 Saved state files

| File in `state/` | How it is kept today | Weekly treatment |
|---|---|---|
| `prior_state.json` | One copy, overwritten each run | Every weekly report writes its result there too, so that the daily one can take over (section 6) |
| `brief_sent_dates.json` | By date, 90 days | Same; the weekly report keeps its own list (G2) |
| `trigger_events_24h.json` | 24 hours | Old daily path only (C6) |
| `indicator_evidence.json` | Updated after the per-signal step | Save once, after all fixed rules (F6) |
| `phase_state.json`, `tcb_state.json`, `rel_strength_state.json` | Last result only, dated by run or not at all | Written by every weekly report as well, dated by trading session (R1–R4) |
| `eps_revisions_running.json` | 60 days, saved inside the per-signal step | Remove repeats (F2); save during collection (G9) |
| `dhcr_state.json` | Last 12 readings | One per week (R8) |
| `capex_guidance_ledger.json`, `event_log.json` | By event date | Safe; catch up October (F5) |
| `indicator_prose_cache.json` | Text reused up to 7 days | Not used in weekly mode (C12) |
| `deep_tier_diagnostics.json` | Date of the last overnight run | Key by report period (G1) |
| `digests/<date>/` | One folder per day | Track by document (C4, C5) |
| `extraction_log_*`, `news_dropped_*`, `layer2_audit_*` | One file per day, 439 files so far | One set per run; read across the whole period where needed (C17) |
| "Consecutive failures" counters (LPDDR, event extraction) | Count runs | Count days (R6, R7) |
| Competitor, ADR and research state | Recomputed, or twice a year | Safe |

### 10.15 Checked, no change needed

- Tape-alarm calculations (15, 20, 25, 250 sessions) use the full daily price history; only the level steps matter (R4).
- Transcript comparison, capex ledger rules and quarterly state are keyed by quarter or event date.
- 30-, 60-, 90- and 180-day pruning, and lookbacks for competitors, ADR and captive ratio.
- Estimate revisions from Yahoo (rolling 30 days), HBM price trend (90 days), matrix signal lookbacks (4 and 8 weeks, by date).
- The transcript searches themselves look back ten days, SEC feeds 30 days.
- Evidence that expires after 35 days (`src/state.py:780–790`).
- `src/main.py`: old daily entry point, called by no workflow. Removed in step 7.

---

## 11. How the weekly run works

### 11.1 One run, nine steps

As built in `src/weekly/` and `weekly.yml`.

1. **Start check.** Clock, `REPORT_CADENCE` and the list of reports decide: do nothing, run the saver, or build the report. This takes seconds and needs no installation.
2. **Collect.** Every closing price of the period, DRAM prices, the contract price of the last month, Micron's share sales, direct feeds, 75 Google searches. All of it is free and therefore comes first. If prices or searches are missing, the run stops here at no cost, and the next hour tries again. From Saturday noon UTC the report goes out anyway and names the gap. Without any price there is no report.
3. **Documents.** Earnings calls and broker notes since the last report, each read once. The notes of Mirae Asset come from the weekday saver.
4. **Lean news steps.** Duplicates out, then score, sort and events (K3). The sorting step writes the one-line note per kept headline, so the signal step still sees why it matters. The writer gets 80 of them: first the articles that the assessments rest on, then the best of each signal in turn, so that one loud story does not fill the list. A story that a website publishes again under a new date is left out: the report remembers the headlines it has read, and four sites that do this often are not read at all.
5. **Signals.** Seventeen are judged once on the evidence of the whole period, every article with its date. The others follow from figures and are decided in code. A signal without news keeps its status (K4). A change the small model proposes goes to the large one. That one sees the rule, the file and the evidence, and has to copy the words that prove the change; code looks them up in the article. Without them the status stays, and the page says why. A step back also needs its reversal. A reason with a figure that does not stand in the evidence is left out.
6. **Fixed rules**, all of them, once: replayed closes, up-only lock, reversal rule, tape alarm, phase. After this the statuses are final. In the daily report some rules run before the writing step and some after it (`src/fast_tier.py:1041–1051`, `:1312–1333`, `:1366–1376`).
7. **Write.** The large model receives final statuses and writes text only, about 400 to 650 words. The sentence "where we stand" of a signal is kept from report to report and written anew only when the week brought something on it.
8. **Check.** Code compares every figure, status, level, date, name and office in the text with the material. Then the large model reads every sentence a second time, lists its claims and copies the proof of each from the articles, word for word. Code looks the proofs up. What has none is cut, and only that part of the sentence. What an analyst house is said to have done must be on file (section 11.6). No story is told twice. **Last, a third look** at every text by itself, with nothing but its sources: who does it in the text, and who in the sources? Beside them stand older headlines on the same thing from the program's own list (`seen.tsv`), which often say plainly what a single one leaves open. Tested on 44 sentences with real headlines: of 21 wrong ones it puts 20 right, and the last one is caught by code. None of the 23 right ones came to harm. The small model missed six of the first eleven, so the large one does it. The report says how many sentences were left out.
9. **Save, send, save.** Report and saved data are pushed as "sending", then the email goes out, then "sent" is noted.

In 169 past runs (4,151 signal verdicts), 18 of the 25 signals never changed after the per-signal step. All 157 differences come from fixed rules in code. So step 6 can safely come before the writing.

The page has 25 signals: the 24 it shares with the daily report, and the HBM captive ratio. The daily report keeps that one in a file of its own; it has stood at "Not fired" since May.

### 11.2 New files

All of them are in `state/weekly/`, so a trial never touches the files of the daily report.

| File | Content | Kept |
|---|---|---|
| `sent.json` | State, tries and time of every report | Always |
| `report_<friday>.json` | The whole report: statuses, prices, texts, and what the next one has to know. There is no second record of "last time" that could disagree with it | 9 |
| `cost.jsonl` | Cost per step, one line for every try | 1 year |
| `saver/<date>.json` | Weekday DRAM prices, headlines of the direct feeds and headlines about analyst houses | 8 weeks |
| `saver/notes/<date>.json` | What the AI took from Mirae Asset's notes, read in the Korean office hours. Not their text | 3 weeks |
| `seen.tsv` | The headlines read so far with their first day, so that an old story under a new date is noticed, and so that the third look finds others on the same thing. It began with the 1,758 the daily report had used | 400 days |
| `contract_prices.csv` | The DDR5 contract price of every month since October 2025, with the day it was known and its source | Always |
| `analysts.tsv` | Every step of every analyst house on SK Hynix, Samsung and Micron: rating, price target, profit estimate, warning, each with its headline and source. 586 steps of 67 houses on 29 December | Always |
| `statuses.tsv` | Every change of every signal since 17 May 2026, so that a new rule can be played back over the past | Always |

**States of a report**

| State | Meaning | What the next start does |
|---|---|---|
| building | A run is at work. Saved before anything is paid for | Stops. After 2 hours 45 minutes the run counts as dead |
| waiting | Prices, searches or the AI service were not available | Tries again |
| error | A fault | Tries again, up to $2 or 24 tries, then opens an issue |
| sending | The report is saved, the email is on its way | Never sends by itself. After an hour an issue asks whether it arrived |
| failed | The mail server refused it | Sends the saved report again, without AI |
| sent | Done | Stops |

The lock is the program's own, because GitHub's did not hold: on 30 May it let four runs work at the same time.

If a report is missed, the next one covers two weeks and says so.

### 11.3 Dates, late runs and holidays

- Every calculation gets an explicit "as of" date instead of the computer's clock. A retry on Monday still reports Friday's close. Samples from past weeks need the same change.
- Korean prices are as of the last Korean session, US prices as of the last US session, both printed in the header.
- If a source was down, the header says so. A missing source is never treated as "nothing happened".
- Market holidays (filled up to the end of 2027) and known events (as far as dates exist) are lists in the code. The report asks for new entries two months before a list runs out.

### 11.4 How the rules in `CLAUDE.md` are kept

| Rule | In the weekly design |
|---|---|
| "From here" numbers must follow "here" | The distance from the peak is computed at Friday's close when the report is built. No percentage is carried over from the last report |
| If one case is computed, all are | No cases any more. If they come back, all three come from one function and one close |
| Prompt rules decay, code checks do not | Every weekly rule that protects a status or a number has a code check: statuses, dates, figures, repeated earnings, wording, length |
| Both legs need the check | Leg one: the fixed rules right after the signals. Leg two: the check before sending |
| A downgrade needs a citable reversal | The entry of the change prints the stored `REVERSAL:` text. A quiet week or a failed source can never lower a protected signal. "Analyst sentiment" steps back only if a house came back, and the entry names it |
| Derived numbers come from their source fields | The age of the decline and every change since the last report are computed from the dates printed next to them |

### 11.5 The contract price: measured every month

**What was wrong.** You were right: contract growth had two points in seven months. Rule and graph went by TrendForce's forecasts for a whole quarter. The last one on file is of 31 March (+58–63%), because the step that reads new ones brings nothing (F3). So the matrix stayed in its top row. The monthly prices were collected all along, but used nowhere.

**What counts now.** The change of the DDR5 16Gb contract price over three months: the price of November against that of August. That gives a new figure every month. It is not an average. Your limits of 30, 20, 10 and 5% stay as they are. TrendForce's forecasts decide nothing any more, so the open ring at the end of the green line is gone too.

| Month | Contract price | In one month | In three months |
|---|---|---|---|
| January 2026 | $28.50 | +37.0% | +227.6% |
| February | $30.00 | +5.3% | +53.8% |
| March | $31.00 | +3.3% | +49.0% |
| April | $35.00 | +12.9% | +22.8% |
| May | $37.50 | +7.1% | +25.0% |
| June | $40.00 | +6.7% | +29.0% |
| July | $45.00 | +12.5% | +28.6% |
| August | $46.50 | +3.3% | +24.0% |
| September | $48.00 | +3.2% | +20.0% |
| October | $50.00 | +4.2% | +11.1% |
| **November** | **$51.00** | **+2.0%** | **+9.7%** |

**What the rule would have said in 2026**

| Signal | Partially fired | Fired |
|---|---|---|
| DRAM Price Evolution | 12 March to 17 May, and from 1 November | From 1 December |
| Spot/contract inverted | 2 March to 19 April, and from 8 December | From 21 December, when the spot price fell below the contract price |

With the forecasts, had every one of them been read, the first signal would have fired on 14 December. The change over a single month would have fired on 1 December as well, but also in March and April, while SK Hynix was still on its way to three times its price.

**Four signals follow it.** The two above are decided by code. "Contract first decline" and "YoY ASP negative" are still read from the news, but a lower price on file fires them whatever the news are read to say. Neither has fired: contracts still rise, only ever more slowly.

**Where it comes from.** TrendForce sets the price at the end of the month. South Korea's trade ministry prints it on the 1st of the next month in its export figures, and the Korean press reprints it the same day. TrendForce's own monthly report is paid.

**Can the live report reach it?** Tested on GitHub's computers, where the report runs, with the report's own code:

| Source | Result |
|---|---|
| TrendForce, price tables and press releases | Open, no bot check |
| Korean news search and press pages | Open. Five articles name $51 for November; October's $50 was found as well |
| Trade ministry | **No answer to GitHub's computers.** Not needed: the press prints the same figure |

**Safeguards.** A price counts only if the same answer also confirms a month already on file. The press pages come first. Only if they do not settle it, the AI searches the web, at most twice. If a month is still missing, the report says so, the signals rest on the month before, and the next report tries again. Cost: less than a cent a month, 3 to 7 cents with a web search.

**Before a return to daily for good**, the daily report has to take over the same rule. Until then it would go on with the forecast of 31 March.

### 11.6 Analyst sentiment and the call at the peak

**What was wrong.** You were right twice. The analyst signal stood at "Partially fired" after Morgan Stanley and Goldman Sachs had cut their targets for SK Hynix by 38% and 43% (F35). And Tier 3 was called "concurrent, at stock peak", although nothing in it was on when the peak came.

**The big picture**, from the saved daily reports:

| Day | SK Hynix against its record | Tier 1 fired | Tier 2 fired | Tier 3 fired | Analysts, by the new rule |
|---|---|---|---|---|---|
| 22 June, record close | 0% | 4 of 6 | 5 of 7 | 0 of 6 | Not fired |
| 29 June | −10% | 4 | 6 | 0 | **Partially fired:** Morgan Stanley warns |
| 3 July | −17% | 4 | 6 | 1 | Partially fired |
| 30 July | −55% | 4 | 5 | 1 | **Fired:** eight Korean brokers cut |
| 8 August, old call of Phase 5 | −51% | 4 | 7 | 2 | Fired |

So the peak came in the middle of Tier 2. Tier 3 confirms the decline, and is named so now. Every way into Phase 5 needed Tier 3 or the analyst signal, and that one could not hear the big houses. Hence the call came almost seven weeks after the peak.

**The memory comes first.** `analysts.tsv` keeps every step of every house, back to January 2025 for Micron and to April 2026 for the Korean stocks. New steps come from the broker table of Naver, the broker notes and the headlines of the week. Nothing is ever overwritten.

**It was not complete at first.** The daily report's searches are all in English, and none asks for a price target of Micron or Samsung. In seven weeks of 2026 with 39 known steps they brought 10. 25 steps since May were missing, among them the December cuts of JPMorgan and Bank of America on Micron. They are added now. The weekly report has eight searches of its own, five of them in Korean. Together with the others they bring 37 of the 39. They are read for the analyst houses only and cost less than one cent in a quiet week. Google News answers the same search differently from one minute to the next, so the weekday saver asks too and keeps what it finds.

**When has a house turned on a stock?** One of these within twelve months is enough:

- **Downgrade:** its rating is below its best, for example Hold after Buy.
- **Target cut:** its price target is 10% or more below its own highest.
- **Profit cut:** it cut its profit estimate by 10% or more.
- **Warning:** it told investors to sell, or that the rise is over or near its end.

Friendly words never take that back. A warning ends with a better rating or a higher target, a cut when the house is back near its best.

**How many have to turn?** All three stocks together, and each house counts once:

| Status | One of these |
|---|---|
| Partially fired | Morgan Stanley or Goldman Sachs · 10% of all houses |
| Fired | Both of them · one of them and 10% of the others · a third of all houses |

Two averages count like 10% of the houses, because no source names every step of every house: the average profit estimate falls by 10% within three months, or the share of Buy ratings by 10 points.

**When is the end of the boom called?**

| Step | Rule |
|---|---|
| Ripe | On one of the last 90 days, at least 3 of the 6 signals of Tier 1 and 4 of the 7 of Tier 2 were fully fired |
| **Peak warning** | Ripe, and the analysts are at least partially fired |
| **Get out**, Phase 5 | Ripe, and on two trading days in a row one of these: the analysts are fired · the tape alarm stands at SELL · the price is 20% below its high of 90 days while the analysts are at least partially fired |
| Back to Phase 4 | On two trading days in a row within 10% of the record, the alarm off SELL, the analysts not fired, fewer than two signals of Tier 3 on |

The old way back was a new high of 90 days. The rebound high of 2 October leaves that window at the end of December, so any bounce in January would have put the report back into the boom, 55% below the record.

**Played back over 2026**

| | Old rule | New rule |
|---|---|---|
| Warning | none | 29 June, 10% below the record |
| Call to get out | 8 August, 51% below | 3 July, 17% below |
| Read in a weekly report | 8 August | both on Saturday 4 July |

From the close of 3 July to the low of 25 November the share lost another 57%. The call of 3 July rests on the tape alarm. On the model's own evidence it comes on 8 July, 29% below (section 11.8).

**What to expect of it**

- This is a fit to one crash, not a proof. The tape alarm was itself tuned on this summer, and the tiers cannot be tested before May 2026, because no older reports exist.
- The crowd is late. In every cycle since 2013 the share was already 17 to 43% below its high when enough houses had turned. In 2026 the average target of about 24 Korean brokers rose until 29 July.
- One leader alone can be wrong. Four times since 2013, Morgan Stanley or Goldman Sachs turned while the share was still within 10% of its high. Morgan Stanley was right in 2018 (Micron lost up to 50% within a year) and in 2026. Goldman Sachs was wrong in 2016 and 2017: Micron more than doubled within a year each time. So one leader is a warning, and the call needs the price or more houses.
- Waiting for both leaders would have been too late in 2026: Goldman Sachs cut on 23 November, two days before the lowest close so far.
- Ratings hardly move: 40 of 41 analysts still rate SK Hynix a Buy, 60% below its record. A signal that waits for Hold would still be waiting.
- It says when to get out, not when to come back.

**Can the live report hear the big houses?** No free list names them, but the headlines do. Once a week the large model reads all headlines with a house and a memory stock. It copies, and code converts the amounts and looks every step up in its headline. A warning needs two publishers. Tested on 18 past weeks, for 21 cents:

| Round | Result |
|---|---|
| 1 | Morgan Stanley's warning of 29 June was missed. 230,000 won became 2.3 million. One headline was taken for a downgrade that never happened |
| 2, repaired | The warning is found in the week to 3 July. No leader turns in the six weeks before the peak. All cuts of November and December are right |

A cut stays out if no headline of the week gives its size. That happened once in 2026 with a global house (UBS on Micron, in November).

**The first build with the new rules on GitHub's machines** (29 December, no email) read both averages of all analysts and 17 headlines. It also showed two false statements, both repaired since:

- **In the headline: "Morgan Stanley downgrades Micron to Sell".** The Sell call came from a private author. Morgan Stanley stood in the same material with its warning of June, and the writer joined the two. Now a fixed check in code asks for proof. A rating of the three stocks, or an advice to sell them, stands in the email only if the memory holds that step of that house. A price target needs the memory or a headline that names the house. What fails is cut out.
- **In the memory: a downgrade of Micron by Citi.** One translated headline had called a lower target a downgrade, and Citi had kept its Buy. Now a downgrade that does not say to which rating needs two publishers, like a warning. The status had not rested on it.

### 11.7 Whose word counts

**What was wrong.** The build of 29 December fired "Guidance cuts" and opened with "Micron cuts its outlook". The only source was a headline of a little-known website. Micron had raised its outlook five days before.

**What counts now.** `publishers.py` holds a list in two groups. The weekly report reads no other website.

| Group | Who | One story is enough to change a status? |
|---|---|---|
| 1 | The companies and authorities, research firms, news agencies, large newspapers, trade papers | Yes |
| 2 | Finance and technology sites that retell others | No. A second publisher has to say the same |
| Not on the list | Everyone else | Not read. Exception: a step of an analyst house, if a second paper tells of it |

- For every change the large model copies the words that prove it, from both publishers if two are needed. Code looks them up.
- If nobody confirms a change, the story is not shown as news either.
- **What is lost:** 16% of the headlines the daily report collects, most of them by sites that copy others. All 85 steps of analyst houses since May that have a headline on file still get through.
- **Tested live** with 19 changes whose right answer is known: 18 right at first, because the reworded question had made the check too careful even with IDC. Reworded once more, 19 of 19. In the next complete build the false claim was gone, and both wrong steps back were refused.

### 11.8 The call and the tape alarm, side by side

**Two systems, one question: is it time to leave?** The model looks for the reasons: the tiers and the analyst houses. The tape alarm looks only at the price and volume of SK Hynix.

| Step | The model | The tape alarm |
|---|---|---|
| Nothing | NORMAL: not ripe, or no big house has turned | CLEAR: no sensor is on |
| First sign | WARNING: ripe, and the analysts at least partially fired | ALERT: one sensor is on |
| In between | none | DE-RISK: a shock and a fall together, or any three sensors |
| Leave | GET OUT: the rule in section 11.6 | SELL: 30% below the high · 20% below after three shocks of its own in ten trading days · DE-RISK and a broken trend |
| Back | The rule in section 11.6 | Ten closes in a row above the 50-day average, and within 15% of the high |

**2026, day by day**

| Day | SK Hynix against its record | Who | What set it off |
|---|---|---|---|
| 5 June | 17 days before the record | Alarm: ALERT | One day of −9.9%. Too early: the share rose another 41% |
| 29 June | −10% | Model: WARNING | Morgan Stanley warns while the cycle is ripe |
| 2 July | −25% | Alarm: SELL | The third shock in eight trading days |
| 3 July | −17% | Model: GET OUT, as built | Only because the alarm stood at SELL for the second day |
| 8 July | −29% | Model: GET OUT, on its own evidence | The second day in a row more than 20% below the high, with the analysts partially fired |

**Earlier tops.** Only the analyst half of the model can be tested there, with the houses that cover Micron, as if the cycle had been ripe:

| Top | Model: warning | Alarm: SELL | Model: get out |
|---|---|---|---|
| 2015 | 18 March, −10% | 14 July, −27% | **16 June, −14%** |
| 2018 | 31 May, −2% | **1 August, −10%** | 13 August, −21% |
| 2021 | 20 May, −18% | **20 July, −20%** | 13 August, −32% |
| 2024 | 12 September, −30% | **5 August, −35%** | 13 September, −32% |
| 2026 | 29 June, −10% | **2 July, −25%** | 8 July, −29% |

So the model usually warns first, the alarm usually says "leave" first, and the model confirms later. In 2021 the first warning went away again for seven weeks.

**Neither is enough alone.** Of 25 alerts since 2011, 16 went away by themselves. On two days in March 2026 the alarm stood at DE-RISK, and the share then more than tripled. In 4 of 11 cases SELL came close to the low. The model in turn was late in 2024, because the houses were.

**Is Saturday soon enough for SELL?** So far yes. At the close of the first session after the Saturday, the share stood on average 3% higher than on the day of SELL. It was lower in 3 of 11 cases, by 7% at most.

**The one link.** In the weekly report the alarm never asks the model. But the model counts two days of SELL as a reason of its own, and stays at "get out" as long as SELL stands. A safety net has to show when the model is wrong, so it should not feed the model. **Proposal:** cut the link and show both next to each other at the top of the report. Today nothing changes with that: both say "leave". You decided on 29 December to let the report run as it is until it is live. So the link stays for now, and the question comes back after the switch.

---

## 12. The weekly report

The page has the look of the daily email: section numbers, headings, the order of sections and signals, colours, boxes, tables, badges and signal names. Its length is new. Tests compare style rules, headings, names and order with the daily code, so the two cannot drift apart unnoticed.

| Report of 26 December | Words | Phone screens | Size of the text | Pictures |
|---|---|---|---|---|
| Daily email | 11,051 | 81 | 176 KB | 4 |
| First weekly sample | 6,632 | 35 | 92 KB | 5 |
| Short version | 1,455 | 8 | 30 KB | 1 |
| **With explanations and all graphs** | **2,621** | **14** | **40 KB** | **5** |

The busy week of 31 July has the same length.

### 12.1 Page order

1. **Header.** Week covered, day of the prices, holidays, sources that could not be reached.
2. **Tape alarm.** Its level, since when, the distance from the peak, and what brings it down again.
3. **Executive summary.** Phase and tier counts, a box "Peak warning" or "Get out" when it comes to that, one box for each change of the week, one headline, two to four points with links, and what to watch next.
4. **§1 Performance overview.** Eleven stocks, then the S&P 500, the Nasdaq 100 and the SOX, with 1D, 1W, 1M, 3M, 6M and 1Y.
5. **§2 Where we stand in the cycle.** The chart with its five phases, when the warning and the call came, and what ends the present phase.
6. **§3 Tier indicators, weekly status.** All 23 signals, each with its status and three short texts: what we look for, where we stand, what is new this week. On a computer these are columns, on a phone three lines.
7. **§4 Deep dive.** DRAM prices with the cycle matrix and the chart of spot and contract. The HBM captive ratio with its matrix, the spectrum bar, what would move the score, and the half-yearly research it is built on. The competitors.
8. **§5 Other news of the week.** At most five stories that stand nowhere else.
9. **§5b Analyst sentiment.** Its status, a graph of the share of houses that have turned, each stock with Morgan Stanley and Goldman Sachs, the steps of the week, and the rule.
10. **§6 Calendar.** The next five weeks, with the signals each date informs.
11. **§7 Data sources.** Counts, what failed and since when, what has been silent for four weeks, and the cost of the report.

A quiet week gets fewer sentences, not filler. In the past, 8 of 27 weeks had no signal change.

### 12.2 What was cut or changed

| Daily email | Weekly report | Why |
|---|---|---|
| Bear, base and bull case, with anchor, peak window and sanity check | Gone | Your wish: the decline is here |
| "EPS revision flip": points for the last 30 days | "Analyst sentiment": where every house stands against its own best of twelve months | Your wish, and F35 (section 11.6) |
| Tier 3 "concurrent, at stock peak" | "Confirms the decline" | Your reading of the summer. The saved reports confirm it |
| Signal and card on the US listing, three searches, five SEC feeds | Gone | Your wish: it is done |
| The same story three or four times | Once | Length |
| Rule, status and long text for every signal | Three short texts: what we look for, where we stand, what is new | Your wish. The names alone do not explain themselves |
| Contract growth from forecasts, two points in seven months | Measured, a point for every month | Your wish, and F3 (section 11.5) |
| Eight cards in section 4 | Three. What the other five said is in section 3 | Length |
| Four charts and the spectrum bar, inside the text | The same five, every week. They travel with the email and are drawn for a phone | Your wish. Gmail does not show pictures built into the text |
| Research on request length and memory need, only as three figures in the text | A table with share and length of the five kinds of AI use, now and before, and a line on what stands at a set minimum | It is what the score rests on |
| Lists of fired signals beside the chart | Gone | Section 3 shows them |
| Calendar of 90 days, empty since September | Five weeks, with dates again | F8. The next reports bring the rest |
| No indices in the price table | S&P 500, Nasdaq 100 and SOX | Your wish. "Pure-plays vs S&P 500" still measures against the S&P 500, because its rule is built on it |
| 1W counts five rows of the price table | 1W counts from the last report, usually Friday to Friday. 1D stays | S1 |
| Phase 5 of the cycle chart begins in the future | It begins at the highest close. A mark shows the SELL alarm of 31 July | Your wish, and F9 |
| Subject with the date only | The week and the number of changes | You see in the inbox whether something moved |
| Wide tables, squeezed on a phone | On a phone or in a narrow window each row becomes a block | Readable without zooming |
| Tier 3 counted out of five | Out of six | F28 |
| A row for each of 161 sources | All counted, only those that failed are named | Length |

**Where the peak stands.** The highest close of SK Hynix was ₩2,919,000 on 22 June 2026, or ₩2,862,938 in the series adjusted for dividends that the report uses. At the end of July the price was already 41% lower: the tape alarm went to SELL on 31 July, and the daily report called Phase 5 on 8 August. So the border between the phases stands at 22 June.

### 12.3 The top of the short sample

> **Memory Cycle Brief — week to Fri 25 Dec: 1 signal changed**
>
> Week ending Friday, December 25, 2026 · prices of Thu 24 Dec
>
> 🛑 **TAPE CIRCUIT BREAKER — LEVEL 3: SELL**
> SK Hynix is **58.9% below** its peak of 22 Jun. Level held since 2 Jul. Steps down after 10 closes in a row above the 50-day average (₩1,221,000) and a price above ₩2,433,000.
>
> **We are currently in Phase 5 (Decline since the peak of 22 Jun).** T1: 5/6 fired (1 partial) | T2: 7/7 fired, was 7/7 (1 partial) | T3: 2/6 fired (1 partial) | T4: 1/4 fired (1 partial)
>
> **NEW TRIGGER EVENT — TIER 2 · Spot/contract inverted — Partially fired → Fired on Mon 21 Dec.** Sellers clear stock before the end of the year, and buyers wait. The spot price usually leads contracts by 6 to 10 weeks.
>
> **DDR5 now costs less on the spot market than under contract, and a new US export law hit chip stocks.**

---

## 13. Steps, tests, switch, way back

Dates assume a yes to decision 5 by Thursday 7 January. A later yes moves steps 6 and 7 by a week.

| Step | What | When | Live on the daily report? |
|---|---|---|---|
| 1 | Small urgent changes | Live since 27 December | Yes |
| 2 | Cheaper news steps, compared on the daily report | Silent test ended on 1 January: no status differs, nothing lost, 12% of the cost | The silent test, yes. The new steps are not needed there any more |
| 3 | Weekly core | Built and tested on 28 December | No |
| 4 | Weekly text and layout; samples for you | Built, shortened and tested on 28 December | No |
| 5 | Preview and two trial emails | 28 December and 1 January, both done | Next to it |
| 6 | Switch | Friday 8 January, first weekly report Saturday 9 January | Replaces it |
| 7 | Bill check, clean-up, cheaper research | After four weekly reports, before 1 April | |
| Next job | The cycle as a whole: from Phase 5 back to Phase 1, and when to come back in | When the weekly report is live, from Saturday 9 January | First on past cycles only |

Tests and trials have cost about $4.40 of AI in total: fourteen test builds $3.05, the tests with known cases $0.38, the tests of the third look $0.49, the tests of the question about analyst headlines $0.21, and the second trial $0.29. I had estimated $1. The extra went into the faults listed in step 5 and into the new analyst rules.

### Step 1 — Small urgent changes *(live since 27 December)*
- Research on 1 April and 1 October only; guard 150 days (K2, W8).
- Stuck-run check: runs that have been active for more than two hours no longer count, and manual starts are never held back (F1).
- Start-time test: one timer for all hours that only writes its start time to its log. No AI, no email, no saved data. It pauses by itself on 31 January. Its first day showed that one timer is not enough (section 7).
- **Tested:** the October situation was replayed with real run records. The old check stops the report, the new one lets it through. Two real runs at the same time still send one email. The full test suite shows no new failure.
- **Still to be seen:** the first daily report with the repaired check, and the first start after Friday 22:00 UTC on 1 January.
- **Way back:** each change is its own commit and can be undone alone.

### Step 2 — Cheaper news steps, compared on the daily report *(silent test from 28 December to 1 January, done)*
- Leaner news steps (K3) with the same AI model. Cost meter, caps, Finnhub key and no questions without news (K4, K6, K7) are part of the weekly report; the daily one can do without them until the switch.
- The 38 signal questions and 400 headlines from section 3.3 become a permanent test set.
- **Silent test.** After each daily report is sent and saved, the same headlines go through the new news steps. Compared: headlines kept and lost, among them those the report used; sorting, analyst moves, price comments, events, all 25 statuses, waiting time and real cost. The results are saved in `state/news_shadow/`, which the report never reads.
- **Its limits.** Half-price calls only, about $0.10 per report and never more than $0.30 a day. It ends by itself after five complete comparisons, on 31 January at the latest. A fault in it cannot stop, change or repeat a report.
- **What it does not show.** The writing step is not repeated with the new input. Different events are listed, but not passed on to the signal questions.
- **Tested before it went live:** the complete daily report was run in the coding environment with the old and the new code. Email, saved data and AI questions were the same.
- You get the list of differences. Only then do the new steps take over, from about $0.44 to about $0.22 a run.
- **Done when** every status difference is explained and the measured cost is within 25% of the estimate.

**The result of the silent test**, five complete reports:

| Report of | Signals with another status | Headlines the report used and the new steps lost | Cost of today's steps | Of the new ones |
|---|---|---|---|---|
| 28 December | 0 of 25 | 0 of 3 | $0.45 | $0.06 |
| 29 December | 0 of 25 | 0 of 2 | $0.47 | $0.06 |
| 30 December | 0 of 25 | 0 of 2 | $0.42 | $0.06 |
| 31 December | 0 of 25 | 0 of 3 | $0.44 | $0.06 |
| 1 January | 0 of 25 | 0 of 4 | $0.40 | $0.03 |
| **All** | **0 of 125** | **0 of 14** | **$2.18** | **$0.26, 12%** |

The weekly report uses these steps, so nothing speaks against them. In the daily report they are not needed any more if it ends on 8 January. The test has ended by itself.

### Step 3 — Weekly core *(built 28 December)*
- Period, start check, workflow, saver, windows, replay of closes, comparison with the last report, way back to daily (rows R, S, C, G, W, L), and the repairs of section 9.
- Shared code only got optional settings whose defaults are today's values. The two daily workflows skip scheduled starts while the setting says `weekly`.

| Checked | Result |
|---|---|
| **The daily report is unchanged.** Complete run without network, old and new code, same inputs | Same email, same AI questions, same saved data |
| **Test suite** | 711 new tests pass, those of steps 4 and 5 included. The 41 known failures are the same, by name; no new one |
| **DRAM price rule** on every day of 2026 | The new monthly rule differs from the daily report on purpose. What it would have said stands in section 11.5 |
| **Analyst rule** on 169 past runs (replaced on 29 December, section 11.6) | Same status in 140. The other 29 are explained: in 11 the daily rule never worked (F2), in 10 the AI had been stricter than the rule and in 8 milder. The same with the repaired weights (F31) |
| **Tape alarm, phase, relative strength** on made-up prices | One weekly replay gives the same as one daily run per session. How often the report runs no longer matters |
| **Report weeks** with late starts, holidays and a missed week | Every week has exactly one report window; a missed one is covered by the next report |
| **Way back**: switch on six past Fridays | Same alarm and relative strength as without a switch. The complete daily report then starts from all 24 statuses the two share |
| **Faults**: AI or mail server down, crash in the middle, two starts at once, a push that is refused | No second email, no report without its texts, and always a next try or an issue |

- **What only the trials can test:** real sources, real AI answers and the real mail server together. The keys exist only in GitHub. What they showed so far stands in step 5.

### Step 4 — Weekly text and layout *(built and shortened 28 December)*
- Text rules, the short page in the look of the daily email, check before sending, preview without email. Repairs F8, F9, F13, F25, F28, F29 and F32. F16 and F30 are gone with the cases and the listing.
- **Checked:** the writer cannot change a status. No "today", "yesterday" or "daily" in the text. The page stays below the size at which Gmail cuts emails. Both samples were looked at from top to bottom, at computer and at phone width, and the quiet one next to the real email of 26 December.
- **Two samples from past data, readable on a phone:**

| Sample | Why |
|---|---|
| **Week ending Fri 31 July 2026** | Busy: several signals moved, the tape alarm went to SELL, and SK Hynix swung by 30% in one day |
| **Week ending Fri 25 December 2026** | Quiet: one change, Korean holiday |

- **Exact in the samples:** signals, phase, tape alarm, DRAM prices, documents, and the stock prices, which come from the daily emails of the same days. The two price signals follow the new monthly rule. **Rebuilt:** the news section, because past news was only partly stored. **Looked up on the web:** the three indices in the December sample, because Yahoo Finance is blocked in the coding environment, and Micron's last share sale. The July sample has only the S&P 500. **Text:** written in the coding session to the weekly rules, because the model key exists only in GitHub.
- **Your answer of 28 December:** start the trials once contract growth is right. It is now measured every month (section 11.5).

### Step 5 — Preview and two trial emails *(28 December to 2 January, done)*
- **On `main` since 28 December**, next to the unchanged daily report. Before that, the complete daily report was run offline with the old and the new code: same email, same AI questions, same saved data.
- **Test builds on GitHub's machines, without an email.** Real sources and the real AI together showed faults that no offline test had found. Each one is repaired and has a test of its own:

| Build | Cost | What it showed | What changed |
|---|---|---|---|
| 1 | $0.30 | The contract price came from a web search although the press pages had it. The page announced as news what only the new price rule had changed. One of 21 stock prices was missing | Press pages first. The first report starts from the statuses of the monthly rule. Missing prices are asked for again |
| 2 | $0.25 | $51.00 from the press alone, and all 21 prices. But two signals stepped back for no good reason | The large model decides every change and has to copy the proof (section 3.3) |
| 3 | $0.15 | Stopped at the last step: the AI service refused the writer's answer form as too large | A small form that never changes, and none at all if it is refused |
| 4 | $0.25 | Complete, and both wrong steps back were refused. Five sentences said more than their sources | Second reading, and rules in code (section 11.1, step 8) |
| 5 | $0.25 | The second reading corrected six texts. But three stories were months old and came under a new date, and a few lines told a thing twice or gave a cause nobody had named | A memory of headlines, the last results of Micron and SK Hynix for the writer, and a proof, copied word for word, for every claim |
| 6, texts only | $0.12 | 16 texts corrected. Four claims without proof stayed in, and a lawsuit of June appeared as news of 26 December | Code cuts what has no proof. Websites that often publish old stories again (10 to 31% of what they had) are left out |
| 7, texts only | $0.11 | A name and an office that no source gives, and a correction that told another story | Names and offices are checked like figures. A fault takes only its part of a sentence along. A correction stays with its story |
| 8, after trial 1, with the new analyst rules | $0.27 | A downgrade in the headline that never happened, and one in the memory (section 11.6) | A call of an analyst house needs its step on file. A downgrade without the new rating needs two publishers |
| 9, with searches of its own | $0.25 | "Guidance cuts" fired on one headline of a little-known website. Micron had raised its outlook | A list of publishers, and a second one for every doubtful change (section 11.7) |
| 10, with that list | $0.27 | The false claim was gone, and 13 texts were corrected. But IDC's PC forecast of April was called "unrevised", four weeks after IDC had lowered it. And a big story was missing, in trial 1 as well: the US took the Chinese DRAM maker CXMT off its list of military companies | The questions also see what the last report said, and no answer may claim that an old figure still stands. News of CXMT and YMTC is always read |
| 11, after trial 2 | $0.25 | Statuses, headline and averages were right. But two of four points told the signal boxes again, and "the first fall after nine rises" stood in no source. Our own record says at least 13 | The writer gets the boxes by name. Rises and months in a row need a source |
| 12 | $0.25 | Two false statements that the second reading had let pass: "CXMT began HBM4E production" (SK Hynix had) and "Micron locked in $172 billion in capex commitments" (its customers had ordered for that much) | A third look at every text by itself, with older headlines beside it (section 11.1, step 8) |
| 13, with the third look | $0.34 | It took out several inventions, such as "further reducing hyperscaler dependence on Nvidia". But it also cut right lines, the one on the contract price among them, and "next year" from a headline of December meant 2027. One false line came through: "Amazon is resisting calls to cut its spending". The headline was the opinion of a private author | The look was set anew and tried on all 25 texts of this page. Headlines in the first person are not printed. "Next year" gets its number |
| 14, with the prepared switch | $0 | No page. It was the fourth build of one morning, and Google refused all its searches. Nothing was paid and nothing sent, as planned. But the run asked on for 95 minutes and would have kept the next start waiting. In 40 daily runs since November at most 41 of 78 searches were refused | Six refusals in a row end a round, so the next start, on another machine, has its turn. The report also waits if fewer than half of the searches were answered; one used to be enough |

- **Check of status changes against known cases:** 19 changes whose right answer is known, 19 decided rightly (section 11.7).
- **Trials.** One line in `weekly.yml` turns them on. The emails are marked "TRIAL" and go only to the mailbox they are sent from. A trial writes only its own files, and the trial ends by itself after the report of 1 January.

| Trial | Week | How |
|---|---|---|
| 1 | To 25 December | Sent on 28 December at 19:25 UTC, started by hand. One email, only to the mailbox it is sent from, identical to the page that was checked before |
| 2 | To 1 January | By itself on Friday 1 January: started at 22:15 UTC, sent at 22:34 UTC, $0.29. One email, only to the mailbox it is sent from |

- **Changed after the first trial, on your reading of it:** the analyst signal, the names of the tiers and the call at the peak (section 11.6). They are live since 29 December, for the weekly report only. The page of 2 January shows them first. Under Data sources it says what only the new rules moved, so that nobody takes it for news of the week.
- **What the first trial does not show.** Its texts are those of build 7 after the final rules, which ran on the recorded answers of the AI. The trial of 2 January is the first complete run with all of them.
- **Trial 1 against the daily report of 28 December:** 22 of the 24 shared signals have the same status. "DRAM Price Evolution" is Fired instead of Partially fired, because the contract price is now measured every month. "PC/smartphone cuts" is Fired instead of Partially fired, because the daily report stepped back on 12 August although nothing had reversed.
- **Trial 2 against the daily report of 1 January:** 19 of the 24 shared signals have the same status. The other five:

| Signal | Weekly | Daily | Why |
|---|---|---|---|
| Contract first decline | Fired | Not fired | The DDR5 contract price fell from $51 to $46 in December, its first fall since spring 2025. The daily report called prices flat and missed it |
| DRAM Price Evolution | Fired | Partially fired | The price of every month instead of an old forecast (section 11.5) |
| Analyst sentiment | Fired | Partially fired | Your new rule (section 11.6) |
| PC/smartphone cuts | Fired | Partially fired | The daily report stepped back on 12 August although nothing had reversed |
| Spot/contract inverted | Not fired | Fired | **A fault of the weekly report**, repaired since (below) |

- **What trial 2 showed, read sentence by sentence against its sources.** All of it is repaired in v3.52.0:

| Fault | Repair |
|---|---|
| "Spot/contract inverted" went off although the spot price had fallen once more. The contract price had come down to it | While the contract price falls, spot has to get back above the price from before the fall ($51). A step back needs a real reversal |
| The headline was missing. A check wanted a source for "for the first time", but a headline names no source, so it could never pass | The check looks at all news of the week. If a headline fails all the same, the program writes one with the change that weighs most |
| Only one point was left in the summary. The others told again what stands right above them | The writer gives six points and knows what stands above. The first four that hold are printed |
| "Spot recovered above contract". It had fallen | The program itself tells why a measured signal changed. And the check knows which way both DDR5 prices went |
| "SK Hynix cutting China demand estimates" stood in place of IDC's forecast. It was Bank of America that had cut its estimates for SK Hynix | The text on where a signal stands stays until its status changes or the same source gives a newer figure |
| "Samsung and SK Hynix will lose government grants". The headline speaks of a town that lives on their taxes | The second reading had taken a note of the sorting step for a proof. Now it sees only what the sources themselves say |
| The new US law on chip exports, which sent Seoul down on 28 December, was there only as a date. The first trial was built on that Monday, so its news counted as known | In normal operation this gap does not exist. News of the export rules is now always read |
| Yahoo's share of Buy ratings could not be read on 1 January | On the first days of a month it goes back two months instead of three |

### Step 6 — Switch *(Friday 8 January, approved on 2 January)*
**All conditions are met:** the second trial arrived before 06:00 UTC on Saturday without help (on Friday at 22:34 UTC), every status difference is explained (step 5), a run cost less than $0.45 ($0.29, and about $0.37 with the third look), and you said yes.

On Friday, in this order:
1. **The last daily report has gone out.** The proof is a commit "Fast tier 2027-01-08T…" on `main`. It usually comes between 13:00 and 17:30 UTC, but in December it was as late as 02:48 UTC on some days. I look at 18:30 UTC and, if need be, again until 21:30 UTC. Then I switch in any case, because the weekly report covers that day.
2. **The newest `main` goes into the prepared branch** `claude/weekly-switch`. All weekly tests have to pass, and of the daily tests exactly the 41 known ones may fail.
3. **The branch goes on `main`** (v3.53.0), before 22:00 UTC. It makes the weekly report the default in the three workflow files. Daily emails and paid weekday runs stop, the weekday saver goes on. Nothing is left for you to set.
4. **Check at once:** the two daily jobs are skipped at their next start, and the weekly one starts in live mode.
5. **The first live report** is built by the first start after 22:00 UTC and goes to everybody who got the daily one. Under its title it says that it comes once a week now, in place of the daily report, because the second reader has not seen the trials.

If something is wrong before 22:00 UTC, I undo the merge, and the daily report goes on.

On Saturday 9 January I check arrival, content, the list of sent reports and the cost. If all is well, I make a new release from `main`, so that no older one can overwrite the new code.

**The way back** is one setting in the browser: `REPORT_CADENCE` = `daily`.

### Step 7 — After four weekly reports
- Compare the cost meter with the real bill.
- Research at half price, before 1 April (K5).
- Remove dead code: the old alerter, `src/main.py`, unused template parts, the unused chart. Update the documentation and `CLAUDE.md`.
- After eight weeks, with your OK: give the new path its own daily mode, test it once and remove the old daily path.

### Next job — The cycle as a whole *(starts when the weekly report is live)*
So far the code knows only the way from Phase 4 to Phase 5 and back to 4. Nothing leads on to Phase 1.
- What Phases 1 to 5 look like in the signals and in the price, and how long they lasted in past cycles.
- When Phase 5 ends and Phase 1 begins: a fixed rule in code, with a reason that can be quoted, in both directions.
- When to come back in: tested on the lows of 2011/12, 2015/16, 2018/19, 2022/23 and 2025 before anything enters the report.
- At the same time: whether to cut the link between the call and the tape alarm (section 11.8).

### Way back

| Situation | Action | Effect |
|---|---|---|
| Weekly report is wrong or late | Set `REPORT_CADENCE` back to `daily` | The next start sends the daily report, with current prices and the statuses of the last weekly report |
| The leaner news steps miss something | Set `REPORT_CADENCE` back to `daily` | The daily report uses the old news steps, at the old price |
| A code fault in the shared part | Undo the merge | The daily code returns; the new files are ignored |
| A repair misbehaves | Undo that one change | Each repair is separate |
| Saved data is damaged | Restore the last good version | Every run is a commit |

**Agreed in advance: go back at once if** two weekly reports in a row miss Saturday noon UTC, or a status in the report differs from the saved one.

---

## 14. Risks

| Risk | Likelihood | Effect | Protection |
|---|---|---|---|
| GitHub loses some of the 24 timers | Low | Report arrives later on Saturday | The first day on `main` shows it. Then a run that waits for the close, and last an outside timer |
| The one weekly run fails | Medium | Report late | Every later attempt retries until Monday; an issue is opened if nothing was sent by Sunday noon UTC |
| Two starts work at the same time | Medium | Double cost, two emails | Own lock, saved before anything is paid for |
| Google refuses part of the searches. It refused 41 on Monday 21 December, 16 the day after, at most 4 on the other days of that week | High | Gaps in the week's news | Slower pace, second round, then a new try every hour until Saturday noon UTC; the report names what is missing |
| The contract price of a month is not found | Low | The price signals rest on the month before | Several press pages, then a web search by the AI, and a new try with the next report; the page says which month is missing |
| A source falls silent for months, as the SEC feeds did (F14) | High | A signal rests on old evidence | The page says since when a source fails and names those silent for four weeks |
| The provider retires today's small model, and the new one judges differently | Medium | Signals move for a technical reason | No voluntary change for judging; the test set from section 3.3 must be passed before a forced one |
| Shorter answers and bigger groups make the news filter worse | Medium | Relevant headlines dropped | Kept lists compared in step 2; dropped headlines stay in the log |
| The AI takes an opinion for a fact, or good news for bad | Medium | A wrong status, and the next report builds on it | The large model decides every change and has to copy the proof. 16 cases with a known answer, all decided rightly, are the test for every later change of these questions |
| The rule for the call at the peak fits only the summer it was made from | Medium | A false alarm, or a call that comes late | It needs a ripe cycle first, and then the price or the analysts on two trading days in a row. Every change of a signal is stored, so the rule can be checked against the next cycle |
| The headlines leave out a step of an analyst house | Medium | The signal turns later | A house counts from its next step at the latest, because the memory knows its best rating and highest target. The averages of all analysts are a second way in |
| A sentence says more than its sources | Medium | You act on something nobody reported | The second reading, the third look and the rules in code (step 8 in section 11.1). They come from the faults of fourteen test builds and two trials (step 5) |
| A week's evidence leads to other verdicts than six daily looks | Medium | Statuses differ from the daily report | Compared on two trials; fixed rules unchanged, except for the contract price |
| The mail app shows the page differently from the browser | Medium | Layout suffers, facts do not | Built only with rules that Gmail and Apple Mail know; the trials go to a real mailbox first |
| The short page leaves out something you would have wanted | Medium | You miss a detail | The saved report keeps all figures and statuses; two trials next to the daily report; each cut can be undone |
| Repairs move signals and look like market news | High | Confusion | Before/after for each; the first weekly report says which changes are corrections |
| Real cost is above the estimate | Low | Smaller saving | Cost meter, caps per run and report, check after four reports |
| Code changes break the live daily report | Low | High | Separate branch, setting defaults to `daily`, reference run |
| An older release is deployed over the new code | Low | High | New release after the switch; documented rule |
| Two code paths drift apart | Medium | Medium | Shared collection and rules; the old path goes after eight weeks |

---

## 15. Test baseline

Run on a separate copy of the repo with Python 3.12, no network and no keys, before anything else.

**1,445 passed, 42 failed, 1 file cannot be loaded** (3 subtests passed). It takes 176 seconds one after the other, or 47 seconds in two parallel groups; the failures are identical both ways. `CHANGES.md` mentions 1,382 passing and a known failing set, but never lists it. This list is now the reference.

| Failures | Reason | Tests |
|---|---|---|
| 31 | The test expects older behaviour | `test_v3_6_0_llm_research.py` (20: `TestSanityCheckTypicalContext` 8, `TestSanityCheckShares` 7, `TestStateFileUpdate` 4, `TestWorkflowFile` 1); `test_v3_7_0_triangulation.py` (9: `TestSynthesizePaths` 4, `TestSynthesizeSharePaths` 2, `TestDisplayLayerMultiplier` 2, `TestProvenanceWrites` 1); `test_v3_7_1_floor_synthesis.py` (1); `test_v3_4_4_adr_and_rendering.py` (1: `test_adr_card_builder_exists`) |
| 8 | The test reads live state that has moved on | `test_indicator_evidence.py` (2: `TestBootstrapFile`); `test_v3_4_4_adr_and_rendering.py` (3: `TestADRBootstrapState`); `test_v3_4_4_competitor.py` (3: `TestCompetitorBootstrapState`) |
| 3 | The test depends on today's date | `test_v3_47_0_scenarios_and_gate.py::test_months_derived_from_window_not_zero`; `test_v3_5_0_event_dedup.py::TestIngestAndEvaluateDedup::test_divergence_detected_on_contradicting_echo`; `test_v3_4_7_lab_blogs_and_curl_cffi.py::TestFetchOrchestrator::test_records_diagnostics_per_blog` |
| 1 file | Imports a function that no longer exists | `test_v3_4_0_dhcr.py` |

A plain `pytest` stops at the file that cannot be loaded; use `pytest --continue-on-collection-errors`. The suite writes into the live `state/` folder, so run it on a copy until step 3 is done. No workflow runs the tests today.

**After step 1:** 1,460 passed, 41 failed, 1 file cannot be loaded. The difference is 14 new tests and one outdated schedule test, now corrected.

**With the weekly report, its new rules and the repairs after the second trial** (v3.52.0): 2,601 passed, 1,088 of them for the weekly report. The same 41 failed.

---

## 16. Corrections and open points

**Compared with earlier versions of this plan**

| Earlier | Now |
|---|---|
| Collect daily with paid runs, write weekly, plus alerts | One paid run a week, no alerts |
| "Cost does not decide this" | Wrong priority. Cost is the goal, and the biggest lever after the schedule, leaner news steps, was missing |
| Newer small model for all small steps | Not for judging. In a test it gave other answers on four signals (section 3.3) |
| October: only the stuck run | The move to public and a possible limit belong to the story (section 8) |
| Paid proxy: left unchanged | Most of its traffic is avoidable (F19) |
| 17 faults | 35: late starts, the missing key, the transcript warning that never runs, one wrong signal status, a flaw in manual starts, and thirteen more found while building (F23 to F35) |
| An identical question keeps its last answer (K4) | Simpler: a signal without news is not asked |
| A change is read twice by the same small model | Not enough. Both readings can make the same mistake. Now the large model decides, with a quote that code looks up (step 5) |
| Two readings of the text are enough | No. A reader who has the whole report before it overlooked who had done something. Now every text is also looked at by itself (step 5, builds 12 and 13) |
| "Spot/contract inverted" ends when spot is above the contract price | Not while the contract price itself falls. Then spot has to get back above the price from before the fall (step 5) |
| A report costs 33 cents | 37 cents, with the third look |
| Faults in the text go back to the writer, who writes everything anew | The new version could bring new faults, and code sees only figures, not claims. Now a second reading proves or corrects the single claims, and code cuts what stays without proof |
| Broker notes are read when the report is built | Mirae Asset's page has been closed to visitors from abroad at the weekend since 23 December. Now the weekday saver reads them in the hours it is open |
| A separate file with the state of the last report | Every report is saved whole, and the next one reads it |
| Switching back starts from recomputed prices and the last texts | The daily report would have started from its own, weeks-old statuses. Every weekly report now fills the files it starts from |
| Forward P/E: no live values | They arrive but are looked up under the wrong name (F13) |
| A page of my own design: a scoreboard, detail cards for some signals only, two charts | Wrong. I had read the template but never looked at a real email. The page now has the look of the daily one (section 12) |
| The full format of the daily email, half as long | Still far too long for a weekly look. Then an eighth of the words, without the cases and the US listing |
| An eighth of the words: signals without news as bare names, graphs only when something moved | Cut too far. The names do not explain themselves, and the graphs are your own work. Now a quarter of the words, with three short texts per signal and all graphs |
| The SEC refusals: cause probable, feed optional | Cause found in the change of 8 August, and a better source connected (F14) |
| One timer for all hours, for the early start | 24 timers. In the test GitHub started a single one only twice in 13 hours (section 7) |
| Contract growth from TrendForce's newest forecast | Still too slow, and dependent on a reading step that had failed since spring. Now measured with the price of every month (section 11.5) |
| "DDR4 has sold below its contract price since 1 April", in the sample of 26 December | Wrong. An old daily text said so, and I had taken it over. DDR4 8Gb costs $38.10 on the spot market and $28.00 under contract. "Spot/contract inverted" is now decided by the two DDR5 prices, and it fired on 21 December |
| The EPS signal with its points of 30 days, taken over from the daily report into the first trial | Blind to the big houses, and it forgot. Now one signal for analyst sentiment with a memory (section 11.6) |
| Phase 5 by the old conditions, dated 8 August | Almost seven weeks after the peak. By the new rule the call comes on 3 July |
| The call of 3 July as the model's own | It rests on the tape alarm, which the model counts as one of its reasons. On its own evidence the call comes on 8 July (section 11.8) |
| Trials on 2 and 9 January, switch on 15 January | 28 December and 1 January, switch on 8 January. You asked for two weeks |
| About $2.95, then $3.05 a month from April | About $2.50. The writing step is now measured; it needs about a third of what I had planned |

**Compared with the earlier skim**

| Earlier note | What the code says |
|---|---|
| Alert after 3 runs without an LPDDR price direction | The limit is 75 runs since v3.41.8 (`src/data/news.py:2126`). A separate alert uses 5 failed runs (R7) |
| News window of 36 hours | Correct, but the Google search has its own two-day limit (C2) |
| Phase flip needs two consecutive runs and five days | Correct, but two runs on the same day count (R1) |
| Keep immediate alerts | None are running today |
| Schedules, 36-hour spot rule, sent-today guards, state saved to the repo | Confirmed |

**How the cost was estimated.** Prompt and answer sizes from 36 run logs (14 November to 26 December); real token counts where the log shows them, otherwise 3.6 characters per token; 26 daily runs a month; 1,100 different headlines to score per week, checked for 700 to 1,600; list prices; half price for batched calls; the research figures from the workflows' own notes, with about a fifth of them counted as search fees. The writing step of the weekly report is measured on the two samples: up to 35,000 characters of rules and material, an answer half as long again as theirs, and one round of corrections.

**How the test in section 3.3 was done.** The signal questions were rebuilt from the saved state and code; their length matches the logged length exactly. The model answered them in the coding environment, without the headline logs' scores or past verdicts. It shows a tendency, not a final result.

**Not verified**

- Real invoices, for the AI and for the proxy.
- One complete run of the final version. Build 13 was complete; the changes after it were tried on the real AI with all texts of its page. A last complete build, without an email, runs on Sunday 3 January, when no daily report needs the searches.
- That GitHub goes on starting the 24 timers as in the first days: 107 starts in 104 hours (section 7).
- That the notes of Mirae Asset are read on every Korean working day. On the two Korean working days since then, 29 and 30 December, the start by timer came within the office hours.
- The warnings of analyst houses before 2026, and the two averages of all analysts: no free source goes back that far.
- How many of the silent sources are broken and how many had nothing to say. 20 of them were empty on both days compared, 1 August and 26 December, but both were Saturdays. After four weekly reports the page names them.
- What froze run #787 in October.
- One of the three date-dependent test failures (lab blogs) was classified from the code, not by moving the clock.
