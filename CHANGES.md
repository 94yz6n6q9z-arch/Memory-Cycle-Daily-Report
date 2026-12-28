# v3.48.0 (2026-12-28) — weekly report, not switched on

Steps 3 and 4 of the move to a weekly report (WEEKLY_MIGRATION_PLAN.md). New
code in src/weekly/ and weekly.yml. Nothing runs until the repository variable
REPORT_CADENCE or WEEKLY_TRIAL is set; how to use them: SETUP.md.
(1) PERIOD — a report covers the time since the last one that was sent, up to
the last finished US session. A missed week goes into the next report.
(2) RULES — tape alarm, cycle phase, relative strength and DRAM price are
judged on every trading day of the period with the rule functions of the daily
brief. A phase change needs two different trading days in both directions.
(3) SIGNALS — asked once per report, with dated articles and the status of the
last report. A change is read a second time and needs the item that decides
it; a step back needs its REVERSAL. Statuses, phase and alarm are final before
a sentence is written.
(4) TEXT — the writer only writes. Code settles the chances within fixed limits
per signal change, compares every figure, level and date with the material,
has faults corrected once and leaves out what still does not fit.
(5) COST — half-price batches, one meter for all AI calls, at most $1 per run
and $2 per report. Free sources come first, so waiting for prices costs nothing.
(6) SENDING — state and report are pushed before the email goes out. An
uncertain end is reported in an issue and never sent again by itself.
(7) BACK TO DAILY — each weekly report fills the four files the daily brief
continues from (src/weekly/handover.py).
(8) SHARED CODE — the daily brief behaves as before. New optional parameters
with the old defaults in news.fetch_google_news, dart, korean_brokers,
transcript_sources, lean_news, competitor_aggregator and
_ingest_capex_guidance_evidence; broker notes carry listed_date_iso as well.
The daily workflows skip scheduled starts while REPORT_CADENCE is weekly.
(9) PAGE — built like the daily email (src/weekly/look.py, layout.py): same
order, headings, colours, boxes, tables and words, and the format decisions of
this change log. Five pictures travel with the email. The text is about half as
long, below the 102 KB at which Gmail cuts an email off; on a phone the wide
tables become cards. Different on purpose: the subject says how many signals
changed; Tier 3 is counted out of its six signals; phase 5 of the cycle chart
starts at the peak; the HBM spectrum is a picture, because its labels were cut
off on a phone; only sources with a problem are listed; the sanity check of the
HBM card counts two signs, because nothing ever filled the third.
(10) TRIALS — an email marked TRIAL goes only to the mailbox it is sent from.
(11) BROKERS — a Korean broker counts the same under its Korean and its English
name. The daily brief gives the Korean spelling the lowest weight.
(12) INSIDER SALES — part 8D of the listing card counts sales at SK Hynix within
90 days. The daily brief also counts purchases and the sales of Micron's managers.
- Checked: complete brief run offline with the old and the new code gives the
  same email, saved state and AI questions. The weekly DRAM rule gives the same
  status in all 173 saved runs with data. After a weekly report the daily brief,
  run offline, starts from all 25 statuses of that report.
- Tests: +502. Failing set identical (41 known ones).

# v3.47.2 (2026-12-27) — silent test of leaner news steps

Step 2 of the move to a weekly report, first half: measure before anything
changes. The daily brief itself is unchanged.
(1) WHAT RUNS — after the brief is sent and saved, the same headlines go
through leaner steps (src/analysis/lean_news.py) with the same small model
and the same scoring rules: 50 headlines per question instead of 10, one line
per answer without a written reason, every kept headline sorted instead of
the first 120, all of it as half-price batches. A signal question is asked
again only if its news block differs from today's.
(2) WHAT IS KEPT — state/news_shadow/<date>.json and <date>_headlines.jsonl:
headlines kept, lost and used in the brief, analyst moves, price comments,
events, all 25 signal statuses, and the cost of both versions as reported by
the AI service. The brief never reads that folder.
(3) LIMITS — never at full price, at most $0.30 a day (about 0.10 expected),
20 minutes, and a fault never fails the job. Ends by itself after five
complete days, on 31 January at the latest.
(4) HOW — src/run_recorder.py copies what the live steps saw and answered,
only when NEWS_SHADOW_DIR is set; only fast_tier.yml sets it.
- Checked: the complete brief run offline with the old and the new code gives
  the same email, saved state and AI questions.
- Tests: +30. Failing set identical (41 known ones).

# v3.47.1 (2026-12-27) — frozen run no longer blocks the brief · research twice a year · start-time test

Step 1 of the move to a weekly report. The daily brief itself is unchanged.
(1) FROZEN RUN — run #787 (2026-10-07) stayed listed as active until
2026-11-14. The concurrency guard in the fast_tier gate (step 4) made every
later run defer to it: 32 publishing days without a brief, all shown as
successful. Fix: runs listed as active for more than two hours no longer
count (a real run is stopped after 55 min, plus at most 55 min of waiting);
an old run that wakes up defers to any newer active one, so there is still
one email; manual starts are never held back.
(2) RESEARCH TWICE A YEAR — context length and inference architecture run on
1 April and 1 October only. Staleness guard 60 -> 150 days, so a start in
between exits without API calls.
(3) START-TIME TEST — start_time_test.yml asks for one start per hour and
logs when GitHub really began. No AI, no email, no saved data. Pauses by
itself on 31 January.
- Tests: +14 (the gate from the workflow file is run against a fake Actions
  API, October case included). Schedule and guard expectations updated,
  among them one that had been out of date since v3.8.0.

# v3.47.0 (2026-08-12) — deterministic trough scenarios · reversal-gated downgrades

Two defects from the Aug-12 brief (Raul):
(1) SCENARIO SCRAMBLE — bear -18% vs base -40% vs bull -25% from-here at
-48% realized drawdown. Root cause: v3.41.17 re-anchored ONLY bear to the
peak band; base/bull passed Sonnet's static from-current anchors through
(authored for Phase-5 entry near the peak) — double-counting the realized
fall. Fix: PHASE5_TROUGH_ANCHORS_FROM_PEAK (bear -65 full historical
magnitude / base -57.5 band mid / bull -50 shallow edge, docx band);
ALL THREE cases re-anchor from the cycle peak every run, from-here return
capped at 0, ordering guaranteed; months-to-trough derived from each
case's own window midpoint (kills "trough in 0mo ... Q1-Q3 2027").
Sonnet keeps probabilities + windows; never authors the returns again.
Today's print: bear -32% / base -18% / bull -3%.
(2) DOWNGRADE-ON-INTENSIFICATION — t1_demand_destruction Fired ->
Partially fired while its own prose said evidence was "INTENSIFYING"
(Windows OEM -7% YoY, Intel low-DD client guide, AMD shipment cuts).
Recurrence of the exact v3.39.7.3 INVALID-DOWNGRADES case on the named
indicator — prompt guards are advisory. Fix: apply_reversal_gate()
(computed_verdicts) at BOTH legs beside the ratchet: for
t1_demand_destruction + t1_oem_inventory, Fired -> lower is rejected
unless the rationale carries a literal "REVERSAL: <condition met>"
token; rejection logged [status-guard] and Fired preserved. Reasoner
prompt gains the Aug-12 counterexample + the REVERSAL contract.
- Superseded expectations updated: v3.41.17 bear test (bear now -65).
- Tests: +7 (scramble fixed w/ today's numbers, months-from-window,
  trough-reached cap, no-op guards, gate reject/allow/scope). Suite
  1,382 passed; failing set byte-identical.

