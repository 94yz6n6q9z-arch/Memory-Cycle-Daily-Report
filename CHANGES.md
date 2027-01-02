# v3.53.0 (2027-01-08) — the weekly report replaces the daily one

The daily report and its overnight job no longer start by themselves. The weekly report goes to everybody who got the
daily one, for the first time with the week to Friday 8 January 2027.
(1) THE WAY BACK — set the repository variable REPORT_CADENCE to daily (Settings → Secrets and variables → Actions →
Variables). The next start sends the daily report. Every weekly report keeps the files it starts from up to date.
(2) THE TRIALS ARE OVER — no email is marked TRIAL any more, and the variable WEEKLY_TRIAL has no effect.
(3) THE PARABOLA BOX no longer points to the daily report for the days between two weekly ones.
(4) THE FIRST ONE says under its title that it comes once a week now, in place of the daily report.
(5) README.md and SETUP.md say so, and how to go back.

# v3.52.0 (2027-01-02) — weekly report: what the second trial showed

The second trial came by itself on Friday 1 January: started 22:15 UTC, sent 22:34 UTC, $0.29. It caught the first fall of
the DDR5 contract price, from $51 to $46, which the daily report of the same day had called flat. Read sentence by
sentence against its sources it had faults. They are repaired here. The daily report is not touched.
(1) SPOT/CONTRACT INVERTED — it went off on 1 January although spot had fallen once more: the contract price had come down
to it. That is no reversal. While the contract price falls, spot now has to get back above the price from before the fall
($51). src/weekly/dram.py, to_reach. The next report judges the last one by this rule once and says so (signals.RULES = 3).
(2) THE HEADLINE WAS LOST — "for the first time" needed a source, but a headline names none, so the check could never pass.
It now looks at all news of the week. Without "in 21 months" or "since 2025" the words are taken out, and "first-ever" is
"first". If a headline fails all the same, the program writes one: the change that weighs most, with its figure.
(3) ONE POINT LEFT IN THE SUMMARY — two of four told again what stands right above them. The writer now gives six, is told
what stands above, and the first four that hold are printed. A point about a change is recognised in other words too.
(4) THE PROGRAM TELLS WHAT IT HAS MEASURED — why a signal changed that follows from figures is no longer written by the AI.
It had made "spot recovered" of a fall. And the check knows which way the spot and the contract price of DDR5 went.
(5) WHERE A SIGNAL STANDS — the text stays until the status changes or the week brings a newer figure from the same source.
IDC's forecast behind "PC/smartphone cuts" had made way for "SK Hynix cutting China demand estimates". It was Bank of
America that had cut its estimates.
(6) NO PROOF FROM A NOTE — "Samsung and SK Hynix will lose government grants" came from a note of the sorting step. The
headline speaks of a town. The second reading and the check now see the title and the words of the source itself, not
that note. For Korean titles the check by code keeps it, because it reads English. The sorting step
(src/analysis/lean_news.py, used by the weekly report and the silent test only) is told to leave open what a headline
leaves open: it had made "a capex commitment" of "Micron Just Locked In $172 Billion".
(7) POLITICS — news of the US chip export rules is always read, like news of CXMT and YMTC. Such stories scored 3 to 7,
and the sorting step threw the law itself out as "not about memory". Now it reaches the writer all the same.
(8) THE FIRST OF A MONTH — Yahoo then lists the ratings of three months only. They go back two months in that case.
(9) COUNTED — "the first drop after nine rises" stood in the silent build, and nobody had said nine. Rises and months in a
row need a source now, and the program gives the number itself: at least 13. "Multiple outlets" need three of them.
(10) A THIRD LOOK (src/weekly/proof.py) — two false statements came through the second reading of a second silent build:
"CXMT began HBM4E production" (SK Hynix had) and "Micron locked in $172 billion in capex commitments" (its customers had
ordered for that much). So at the end every text is looked at once more by itself, with nothing but its sources: who does
it in the text, and who in the sources? Beside them stand older headlines on the same thing from the program's own list
(state/weekly/seen.tsv). It knew both answers: "SK Hynix starts mass production of HBM4E", "Micron's $172 billion order
book". Tested on 44 sentences with real headlines: of 21 wrong ones the large model puts 20 right, and it leaves all 23
right ones as they are. The small model misses six of the first eleven, so the large one does it, for about 8 cents a
report. If it cannot be asked, the report goes out with the other checks and says so. In a third silent build it cut too
much, so it was set anew and tried on all 25 texts of that page: the verdict counts and not the letter of a proof, and a
correction that does not fit takes only the wrong part along. A new text on where a signal stands gets this look as well.
(11) THE SAME BY CODE, where code can — what an amount is for needs a source, in the text and in the notes of the sorting
step. A headline that hides who it is ("this place", "this memory stock") reaches nobody; that was the one sentence the
third look let pass. The price of a module ($1,700) no longer stands beside that of a chip ($46) without a word. What a
private author guesses is no news of a signal, and a headline in the first person is not printed: "Amazon: Wall Street
Wants Spending Cuts-I Don't" had become "Amazon is resisting calls to cut its spending". "Next year" in a headline of
December carries its number, 2027. "Upgrade limits" are no upgrade by an analyst house.
(12) A BLOCKED MACHINE GIVES UP EARLY — on 2 January Google refused all searches of the fourth build of one morning, and the
run asked on for 95 minutes. Six refusals in a row now end a round, so the next start, on another machine, has its turn
(src/weekly/collect.py). And the report waits if fewer than half of the searches were answered; one answer used to be
enough. From Saturday noon UTC it goes out anyway and names the gap, as before. In 40 daily runs since November at most
41 of 78 searches were refused.
(13) THE SAVED REPORT of 1 January has its texts on where the signals stand from the week before, three of them in plainer
words, and the change of (1) is out of state/weekly/statuses.tsv. The email that went out is unchanged.
(14) TESTS — 123 new ones, most of them with the sentences of this trial and of the silent builds after it.

# v3.51.0 (2027-01-01) — one circuit breaker, two modes: the parabola mode in the weekly report, and no S&P close from the future

No brand is live, so the daily brief and the weekly report read as before.
(1) ONE CIRCUIT BREAKER — ruling of 2027-01-01: it is one circuit breaker. Normally the tape alarm decides. From the
day SK Hynix is branded a parabola candidate until that run is over, the Parabola Circuit Breaker decides: no alarm
while its stop holds, SELL once a close is below it. v3.50.0 built this into the daily brief. Now the weekly report
has it too, so it stays when the daily brief is switched off.
(2) WEEKLY REPORT — every session since the last report is played back as before (src/weekly/replay.py), and on each
one the hand-over is the function the daily brief uses. A test plays a whole run both ways: both reports say the same
about every session. The level that decides goes to the phase rule (two days of SELL), the box on top, the subject
line, the mark in the chart and the writer. The tape alarm goes on counting behind it. Its own level is kept apart,
and that is what the file for the daily brief gets (state/tcb_state.json), so a way back to daily finds its count.
(3) THE BOX ON TOP — the headings of the daily email. While the stop holds: the brand day, the highest close, the
stop for the next session, closes that did not count, what the tape alarm reads on its own. It says: "The stop moves
every session and this report comes once a week: the daily report follows it day by day." Once stopped out: the close
and the stop it fell below, what was kept of the highest close, and when the run is over.
(4) THE PAST STAYS — runs branded before 1 January 2027 stay with the tape alarm (replay.PARABOLA_FROM). The rule was
chosen on that day with the runs of 2025 and 2026 in view. Played back, those months show what the tape alarm said
(SELL on 2 July 2026), not the exit of a rule fitted to them (1 July). So the first report with the rules of
28 December, which plays a year back, reads the same with and without this version.
(5) CORRECTION OF v3.50.0 — market-wide shock days. v3.50.0 let the S&P close of the same date count for a Korean
session. Seoul closes 14 hours before New York, so that close is not known at the Korean close. The daily brief could
have said SELL in the afternoon and taken it back a day later, once New York had fallen. Now only S&P sessions of
earlier dates count, so what a run says about a day never changes afterwards. For SK Hynix in 2026 nothing changes:
31 March is still the only close that did not count, and the exit is 1 July at ₩2,560,000. Backtest with the same
correction for every listing outside the US: 64.3% of the peak kept on 18 chip parabolas (before: 64.5%), this cycle
63.5% on average and 75% in the middle (unchanged), earlier chips 65.6% (66.1%), all sectors 58.0% (57.5%). The day of
the exit differs in 9 of 285 candidates.
(6) PRICES — a brand needs a 3-year high. The weekly report asks for five years of closes from the source of the tape
alarm, as the daily brief does. Without them it uses the three years of its price table.
(7) FAILURE — if the parabola mode cannot be computed, the tape alarm decides alone and the report says so among its
notes on sources. While no day can be a brand, nothing of it is computed at all.
(8) LIMITS — a weekly report reads a stop late: a close below it on Monday is told on Saturday. The phase of the
cycle is not touched by the parabola mode.
(9) TESTS — 21 new for the weekly report (tests/test_weekly_parabola.py), on the real closes of 2023 to 2026 and on
the same closes moved a year on; 1 new and 1 changed for the rule. Whole suite: 2,464 pass; the 41 failures and one
file that cannot be imported are the same as before v3.50.0.

# v3.50.0 (2027-01-01) — Parabola Circuit Breaker: the exit rule while the stock is a parabola candidate

Today's brief does not change: no brand is live, so the verdict of the Tape Circuit
Breaker passes through untouched. The weekly report is unchanged.
(1) WHY — the Tape Circuit Breaker is the general breaker. Its stop-out depth is 30%
below the high, so on a parabola it gives back about a third of the peak before it
says SELL. A tighter general stop is knocked out by the setbacks a parabola has on
the way up. Ruling of 2027-01-01: once the stock is branded a parabola candidate the
Parabola Circuit Breaker decides. Outside of that the Tape Circuit Breaker decides.
(2) THE RULE (src/analysis/parabola_circuit_breaker.py, daily closes, no AI) —
Brand: the first day the close is up 4x in six months (126 sessions) while within 5%
of its 3-year high. Entry is that close. First stop: 30% below entry. Every session
the stop moves toward the highest close since the brand: stop = stop + speed x
(highest close - stop), and it is never above the lower of the two previous closes.
Speed: 0.015 on the brand day, +0.001 at every new closing high, at most 0.075. Once
the highest close has doubled the entry the speed is 0.10. Exit: a close below the
stop. On a market-wide shock day (the Tape Circuit Breaker's own S&P 500 test) a
close below the stop does not count, unless the close is at or below the first stop
or 35% below the highest close. The brand lapses after 126 sessions without a new
closing high. The next brand is possible only once the old run is over: the close
has fallen 50% from the run's high, or 126 sessions have passed without a new high.
(3) WHO DECIDES — three states. Brand live and the stop holds: the Parabola Circuit
Breaker decides, a blue banner shows the stop for the next close, and the peak is
treated as still ahead. Stop hit and the run not over: it decides, SELL, red banner,
post-peak wording from the run's high. No brand, or the run is over: the Tape
Circuit Breaker, exactly as before. While the Parabola Circuit Breaker decides, what
the Tape Circuit Breaker reads on its own is shown in the banner as a side note. If
the price makes a new high after the exit, the SELL stays (the rule does not
re-enter), but the brief no longer says that the peak is behind us.
(4) SK HYNIX 2026, the check values — brand 26 February at ₩1,099,000, first stop
₩769,300. 31 March: close ₩807,000 below the stop ₩862,563, excused (Iran, a
market-wide shock day). 27 May: doubled, speed 0.10. 22 June: peak ₩2,919,000, stop
₩2,251,692. 1 July: close ₩2,560,000 below the stop ₩2,599,829, EXIT at 88% of the
peak and 2.33x the entry. 29 July: 52% below the high, the run is over and the
episode counts as a real parabola. No brand since. These values are tests on real
closes, and each date is computed on a price history cut at that date.
(5) EVIDENCE (branch claude/bubble-backtest, bubble_backtest/results/pcb_summary.md)
— 18 real chip parabolas: the exit kept 64.5% of the peak on average. The 11 of this
cycle: 63.5% on average, 75% in the middle. Micron 85%, SK Hynix 88%, Kioxia 81%,
SanDisk 75%; Western Digital 36% and AXT 13% were stopped out months before their
peak. Of all 57 chip candidates, 49% lose money from the brand price; the typical
loss is 23%, the worst 34%. About 100 variants were tried on 18 cases, so the lead
over a plain trailing stop (+4.9 points, 80% range -0.8 to +10.6) is not proven.
(6) STATE AND FAILURE — every run computes the whole path again from the price
history, so a missed day cannot lose the brand. state/pcb_state.json is the record
of the last run. If prices cannot be fetched while the Parabola Circuit Breaker
decides, the stored verdict is shown and marked STALE, as the Tape Circuit Breaker
does. If it fails in any other way the Tape Circuit Breaker decides alone and the
brief goes out. Prices are the dividend-adjusted closes the Tape Circuit Breaker
uses, so the won amounts in the brief are about 2% below the prints of 2026; every
date above is the same on adjusted closes (checked).
(7) LIMITS — the weekly report still reads the Tape Circuit Breaker directly. The
phase of the framework (Phase 5 since 8 August) is not touched: a new brand would
show "run live" beside scenarios that are anchored to the trough. Neither matters
while no brand is live; a new brand needs a close 4x above the close of six months
earlier.
(8) TESTS — 22 new (tests/test_v3_50_0_parabola_circuit_breaker.py). Whole suite:
2,442 pass; the 41 failures and one file that cannot be imported are the same as
before this change.

# v3.49.2 (2026-12-29) — weekly report: a complete memory of analyst houses, searches of its own, and whose word counts

Only the weekly report changes. The daily brief is unchanged.
(1) MEMORY — 25 steps since May 2026 were missing in state/weekly/analysts.tsv. The
largest: JPMorgan ($1,540 → $1,075), Bank of America ($1,550 → $950), Raymond James
($1,500 → $990) and Needham ($1,650 → $1,100) on Micron, CLSA on SK Hynix (₩3.7M →
₩2.2M), HSBC on all three. Added, each with its source, after a look through 10,367
headlines of all weeks since May. 41 of 64 houses have turned now (before: 34 of
59). No status changes, on no day.
(2) CAUSE — the weekly report used the news searches of the daily brief. They are
all in English, and none asks for a price target of Micron or Samsung. In seven
weeks of 2026 with 39 known steps they brought 10. With eight searches more
(collect.CALLS, five of them in Korean) it is 37 of 39. These headlines are read
for the analyst houses only, so they do not cost money as news.
(3) EVERY WEEKDAY — Google News answers the same search differently from one minute
to the next. Raymond James's cut was there at 01:23 and missing at 01:29. So the
weekday saver asks as well and keeps the headlines with a house and a stock.
(4) AMOUNTS — “cuts Micron target by $300” was read as a target of $300, and
“$1,200.00” as two numbers. Now the size of a cut and the old target never count as
the new one. In 187 amounts of real headlines the rule turns away 25, all rightly.
A target of more than a year ago is no measure for a new one.
(5) CHECK — tried on seven months of the daily brief. It would have cut out no true
rating change, and at least three false ones: “Goldman Sachs upgrade” of Micron (23
June, it stayed at Neutral until 3 December), “Morgan Stanley downgraded MU” (25
July, Overweight since October 2025) and “Bernstein downgraded to Sell” (12 December,
it was Market Perform). In “BNK's SK Hynix target cut” the stock before the noun
counts now.
(6) WHOSE WORD COUNTS — a preview had fired “Guidance cuts” and opened with “Micron
cuts its outlook”. The only source was a headline of an unknown website. Micron had
raised its outlook five days before. The weekly report now reads only the
publishers in src/weekly/publishers.py. They stand for 84% of the headlines of the
daily brief. A status changes on a document, or on one story of a news agency, a
large paper or a research firm. For everyone else a second publisher has to say the
same, with a quote that code looks up. If nobody does, the story is not shown as
news either. A step of an analyst house that only an unknown website reports needs a
second paper that tells of it. All 85 steps since May with a headline on file still
get through.
(7) AN OLD FIGURE — another preview called IDC's PC forecast of April (−11.3%)
“unrevised”. IDC had lowered it to −13.9% on 2 December, and the last report had
said so. The questions about a signal only knew the file of the daily brief, which
grows when a status changes. Now they also see what the last report said, and no
answer may claim that an old figure still stands.
(8) CHINESE RIVALS — on 28 December the US took CXMT off its list of military
companies, and Micron fell. The trial report collected the story and did not read
it: the rules for the score only know the capacity of CXMT, so it got a 6 where 250
others had more. Headlines that name CXMT or YMTC are now always read. They are a
handful a week.

# v3.49.1 (2026-12-29) — weekly report: a call of an analyst only if it is on file

The first build on GitHub's machines with the new rules sent nothing and showed
two false statements. The daily brief is unchanged.
(1) HEADLINE — “… as Morgan Stanley downgrades Micron to Sell”. A private author on
Seeking Alpha had said Sell. The rule to name the firm asked for a name, Morgan
Stanley stood in the material with its warning of June, and the second reading let
it pass. New fixed check (src/weekly/calls.py): a rating of the three stocks and an
advice to sell them need the step of that house in the memory. A target, an
estimate or another warning needs it too, or a headline that tells it of the same
house. What fails is cut out of the text. The same check finds the “two Micron
downgrades to Sell” of an earlier build, which were the same private author twice.
(2) MEMORY — “Citi's Micron Downgrade Was the Key” (a translated headline) was a
lower target, Citi had kept its Buy. A downgrade that does not say to which rating
now needs two publishers, like a warning. The real ones of 2026 stood in four
papers and more. The false line is out of the file; no status had rested on it.
(3) TEXT — a sentence can now be cut before “as”, “while” or “after” with a name
behind it, so that a true first half stays.

# v3.49.0 (2026-12-29) — weekly report: analyst sentiment with a memory, and an earlier call at the peak

Only the weekly report changes. The daily brief keeps its rules until the switch.
(1) WHAT WAS WRONG — “EPS revision flip” stood at Partially fired while Morgan
Stanley and Goldman Sachs had cut their targets by up to 43%. Three reasons: its
list held no global house, it forgot what a broker had said before after two
months (eleven cuts of 14% to 52% were saved without the old target and never
counted), and it did not look at ratings at all (BNK took Samsung from Buy to
Hold on 14 September).
(2) MEMORY — state/weekly/analysts.tsv keeps every step of every house: rating,
price target, profit estimate, warning. 521 lines from 63 houses, Micron back to
January 2025, the Korean stocks to April 2026. It is added to, never
overwritten. Sources: the broker table of Naver, the broker notes, the headlines
of the week.
(3) SIGNAL — it is called “Analyst sentiment” now (same id, src/weekly/
analysts.py). A house has turned on a stock if within twelve months its rating
is below its best, its target 10% or more below its highest, its profit estimate
was cut by 10%, or it warned investors: to sell, or that the rise is near its
end. Words alone never take that back, only a better rating or a higher target.
Partially fired: Morgan Stanley or Goldman Sachs, or 10% of all houses. Fired:
both, or one of them and 10% of the others, or a third of all. If within three
months the average profit estimate falls 10% or the share of Buy ratings 10
points, that counts like 10% of the houses. A step back needs a house that came
back; new houses on file are none.
(4) GLOBAL HOUSES — no free list names them, the headlines do. One question a
week (src/weekly/houses.py), about a cent. The model copies, the code converts
the amounts and looks everything up in the headline. A warning needs two
publishers. Tested on 18 past weeks: Morgan Stanley's warnings of 29 June to 2
July are found in the week to 3 July, no leader turns before the peak, and all
steps of November and December fit the memory. A cut stays out if no headline
gives its size.
(5) THE PEAK — at the record close of 22 June, 4 of 6 signals of Tier 1 and 5 of
7 of Tier 2 were fired, and none of Tier 3 or 4. Tier 3 was called concurrent and
is not: it confirms the decline. Every way to phase 5 needed it or the analyst
signal, so the call came on 8 August, 51% below the record.
(6) NEW RULE — src/weekly/cycle.py. The cycle is ripe if within 90 days 3 signals
of Tier 1 and 4 of Tier 2 were fully fired. Then analysts who begin to turn are a
warning, and phase 5 begins when on two trading days the tape alarm stands at
SELL, or the analysts are fully fired, or the price is 20% below its high of 90
days while they have begun. Back to phase 4 only within 10% of the record, with
the alarm off SELL. The old way back, a new high of 90 days, would have been
open to any bounce from January on.
(7) PLAYED BACK — 2026: warning on 29 June (10% below the record), call on 3 July
(17% below). A weekly report would have shown both on 4 July. That is a fit to one
crash, not a proof. Over all cycles since 2013 the crowd of analysts was late every
time (17% to 43% below the high). A leader turned four times with the share within
10% of its high: Morgan Stanley was right in 2018 and 2026, Goldman Sachs wrong in
2016 and 2017, when Micron doubled within a year. Hence “Partially” for one, and
the price as a second witness.
(8) RECORD — state/weekly/statuses.tsv holds every change of every signal since
17 May 2026, so the next change of a rule can be played back. The first report
with new rules judges the last one anew and says so under Data sources; what only
the rules changed is no news of the week.
(9) PAGE — section 5b has the status, a graph of the share of houses that turned,
each stock and both leaders, the steps of the week. Boxes on top: PEAK WARNING and
GET OUT.

# v3.48.1 (2026-12-28) — weekly report: trial on

The weekly report runs next to the daily one, with TRIAL in the subject and
only to the mailbox it is sent from. The daily brief is unchanged.
(1) TWO REPORTS — the week to 25 December and the week to 1 January. Then the
trial ends by itself (LAST_TRIAL in src/weekly/start.py). Only the weekday saver
goes on, so the first real report finds its prices and headlines.
(2) SETTINGS — WEEKLY_TRIAL = off ends the trial at once. REPORT_CADENCE =
weekly makes the switch: the daily brief stops, the weekly report goes to
everybody. Both are repository variables; see SETUP.md.
(3) FIRST REPORT — it compares itself with the daily brief, which judges DRAM
prices by a forecast. “DRAM Price Evolution” and “Spot/contract inverted” now
start where the monthly contract price had them on that day. Otherwise the first
report would have announced as news of the week what only the other rule changed.
(4) CONTRACT PRICE — the preview of 28 December found November's $51.00 by
itself, but by a web search it did not need: the pages of the Korean press had
it already. The model now gets those pages first and searches the web only if
they do not settle it.
(5) LOST PRICES — Yahoo's library lost one of 21 prices in that run (TSMC,
“database is locked”). Lost ones are now asked again.
(6) A WRONG STEP BACK — on 12 August the daily brief lowered “PC/smartphone
cuts” from Fired to Partially fired although nothing had reversed; v3.47.0
blocks only new cases. The first weekly report starts from Fired again and names
that as a correction, not as news of the week.
(7) EVERY CHANGE IS CHECKED — the second preview took two signals back, both for
no good reason: the small model had made the same mistake in both readings. Now
the model that writes the report gets every proposed change with the rule of the
signal and its articles, and must quote the decisive one word for word. Code
looks the quote up in that article. Without it the status stays, and the page
says why. Tested on 16 cases with a known answer, all decided rightly: six false
alarms, two real cases of the week, eight clear changes. Up to one cent each.
(8) PROFIT AGAINST ESTIMATES — by how much Micron and SK Hynix beat them comes
from Finnhub. Articles often leave it out, and “EPS miss / beat narrows” hangs
on it.
(9) PAGE — “New this week” no longer says that nothing happened, nor repeats the
figure beside it. “For the first time” needs a source that says so. At most
three sources follow a sentence. Mirae Asset and the Korean analyst targets are
named as not reachable if only an error came back.
(10) TWO READERS — in the fourth preview five sentences said more than their
sources: one private author on Seeking Alpha had become “two sell-side
downgrades”, a sum of money stood beside articles on something else. Now the
model reads every text a second time, claim by claim, against the articles it
names, and corrects it (src/weekly/editor.py). That takes the place of a second
version of the whole text and costs the same. Code then holds back a figure that
no named article gives, and the call of an analyst without the name of the firm.
(11) ASSESSMENTS — a reason with a figure that does not stand in the evidence is
left out, and each reason is traced back to its article. That article is in the
news list, which now takes turns among the signals: SK Hynix's HBM4E alone had
filled a third of it.
(12) ANSWER FORM — the service refused the writer's form as too large (third
preview). It is now the same small one whatever the week brings. If a form is
refused all the same, the question is asked again without it.
(13) MIRAE ASSET — since 23 December its page answers visitors from abroad only
on Korean working days from 7:30 to 18:00. The weekday saver now reads its notes
in these hours, every day, and the report takes them from there. The small model
reads a new note at once, for about a cent that the report saves on Saturday. Only
its answer is stored, as for the daily brief, neither the text nor the page: the
repository is public.
(14) OLD STORIES — websites publish an old story again under a new date, and the
search takes it for new: in the fifth preview Micron's outlook of June came back
as news of 27 December, and two more like it. state/weekly/seen.tsv keeps the
headlines read so far with their first day (src/weekly/seen.py). One from before
the period is left out. The list starts with the 1,758 stories the daily brief had
used. The writer also gets the last results of Micron and SK Hynix (Finnhub), so
that figures of an older quarter stand out.
(15) WHERE WE STAND — the writer saw only this week's assessment and wrote its news
twice. It now also gets the older note, on which the status often rests. A line
that repeats that text is a fault. The second reader has to copy a proof for every
claim. “Dec 18–28” is no longer read as two figures.
(16) RULES IN CODE — the sixth test wrote only the texts anew. The second reader now
found 16 claims without proof, but left four of them in. So code takes them out. It
also holds back a line without a news item, a story told under a second signal and a
point that repeats the change above it. The page leaves a sentence out of “where we
stand” when “new this week” tells it. The next report prints it again.
The seventh test showed four more: orders “shifted to CXMT” (from an old note), a
director called “officer”, a share that fell “on the news” although no source says
so, and a new story put in place of a repeated one. Names and offices now have to
stand in the source like figures (`names.py`). A lasting text may not be put together
from two sentences. A correction stays with its story. A fault takes only its part of
a text along, not the whole text.
(17) REPRINTS — Stocktwits (31%), Mashable (23%), TradingKey (14%) and scanx.trade
(10%) bring that share of their stories again under a new date, measured on 18,104
headlines of the daily brief since May. The weekly report no longer reads them. One
of them had the price-fixing lawsuit of June as news of 26 December. The writer also
gets the day on which SK Hynix and Samsung last reported.
- Tests: +141. Failing set identical to the known one.

# v3.48.0 (2026-12-28) — weekly report, not switched on

Steps 3 and 4 of the move to a weekly report (WEEKLY_MIGRATION_PLAN.md). New
code in src/weekly/ and weekly.yml. Nothing runs until the repository variable
REPORT_CADENCE or WEEKLY_TRIAL is set; how to use them: SETUP.md.
(1) PERIOD — a report covers the time since the last one that was sent, up to
the last finished US session. A missed week goes into the next report.
(2) RULES — tape alarm, cycle phase, relative strength and DRAM price are
judged on every trading day of the period with the rule functions of the daily
brief. A phase change needs two different trading days in both directions. The
DRAM matrix keeps its limits but goes by measured contract prices, see (19).
(3) SIGNALS — asked once per report, with dated articles and the status of the
last report. A change is read a second time and needs the item that decides
it; a step back needs its REVERSAL. Statuses, phase and alarm are final before
a sentence is written.
(4) TEXT — the writer only writes, about 400 to 650 words. Code compares every
figure, level and date with the material, has faults corrected once and leaves
out what still does not fit.
(5) COST — about 33 cents per report: half-price batches, one meter for all AI
calls, at most $1 per run and $2 per report. Free sources come first, so waiting
for prices costs nothing.
(6) SENDING — state and report are pushed before the email goes out. An
uncertain end is reported in an issue and never sent again by itself.
(7) BACK TO DAILY — each weekly report fills the four files the daily brief
continues from (src/weekly/handover.py). The daily brief writes its cases anew.
(8) SHARED CODE — the daily brief behaves as before. New optional parameters
with the old defaults in news.fetch_google_news, dart, korean_brokers,
transcript_sources, lean_news, competitor_aggregator and
_ingest_capex_guidance_evidence; broker notes carry listed_date_iso as well.
The daily workflows skip scheduled starts while REPORT_CADENCE is weekly.
(9) PAGE — the daily email cut down to what a week needs (src/weekly/look.py,
layout.py): same order of sections, headings, colours, boxes, tables and signal
names, but about 2,600 words instead of 11,000, or 14 phone screens instead of 81.
Every signal has three short texts: what we look for, where we stand, what is new
this week. A story stands in one place. The sentence on where a signal stands is
kept from report to report until news on it comes in. On a phone wide tables
become blocks. The subject says how many signals changed; Tier 3 is counted out
of its six signals; the calendar covers five weeks.
(10) LEFT OUT — the bear, base and bull cases with anchor and sanity check: they
no longer help in phase 5. The US listing, which is done: its card and rules,
three Google searches and five of the six SEC feeds. The sixth: see (15).
(11) PRICES — the last day (1D) stands next to the week (1W). The indices are the
S&P 500 (^GSPC), the Nasdaq 100 (^NDX) and the SOX (^SOX).
(12) GRAPHS — all of them, every week, as pictures that travel with the email:
cycle chart, DRAM cycle matrix, DDR5 spot and contract, DHCR matrix, captive-ratio
spectrum. In the cycle chart the highest close lies on the border between phases
4 and 5, and the day of the SELL alarm is marked.
(13) TRIALS — an email marked TRIAL goes only to the mailbox it is sent from.
(14) BROKERS — a Korean broker counts the same under its Korean and its English
name. The daily brief gives the Korean spelling the lowest weight. The table of
section 5b follows the rule of the EPS signal, stock by stock.
(15) INSIDER SALES — the SEC has refused all six feeds since 8 August (v3.46.1):
the change for another feed took the contact line out of the requests. Even a
working feed gives titles only, without seller and amount. The weekly report reads
the sales of Micron's managers from Finnhub. The daily brief is unchanged.
(16) SILENT SOURCES — a source that fails is shown with the day since when, and
one that brought nothing in four reports in a row is named.
(17) CAPTIVE RATIO — the card shows the score, what it is made of, what would move
it, and the half-yearly research behind it with the figures before (captive.py).
AI sales count only quarters that have a yearly figure: $121B. The daily brief
takes the newest entry even if that figure is missing, so companies drop out of
its sum: $97B today, $49B from 31 December. It is unchanged.
(18) TIMERS — weekly.yml has 24 of them, one per hour. The start-time test of
v3.47.1 has one for all hours, and it began only twice in its first 13 hours:
GitHub keeps one start of a timer waiting, and what falls due meanwhile is lost.
The three separate timers of each daily job all started on 198 of 199 job days
since September, up to 21 hours late.
(19) CONTRACT PRICE — contract growth had two points in seven months. It rested on
TrendForce's forecasts for a quarter, and the last one on file is of 31 March 2026
(+58-63%): the step that reads new ones brings nothing. Now it is measured: the
change of the DDR5 16Gb contract price over three months, a new figure every month
(contracts.py, state/weekly/contract_prices.csv, complete since October 2025).
South Korea's trade ministry prints TrendForce's price on the 1st of the next
month. Its server does not answer GitHub's computers, so the report reads what
the Korean press reprints and lets the AI search the web if that is not enough. A
price counts only if the same answer also confirms a month on file. If a month is
missing, the report says so. “Spot/contract inverted” now follows from the two
prices by code, and a lower contract price fires “Contract first decline” and
“YoY ASP negative” whatever the news are read to say.
Replay of 2026: DRAM price partly fired from 12 March to 17 May and from 1
November, fired from 1 December. The forecasts, had every one been read: fired
from 14 December. The change over one month, with a third of the limits: also from
1 December, but on in March and April too, while SK Hynix was still rising to
three times its price. The daily brief is unchanged and still goes by the
forecast of 31 March.
- Checked: complete brief run offline with the old and the new code gives the
  same email, saved state and AI questions. After a weekly report the daily
  brief, run offline, starts from all 24 statuses the two reports share.
- Tests: +585. Failing set identical (41 known ones).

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

