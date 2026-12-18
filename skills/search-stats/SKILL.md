---
name: search-stats
description: Statistics for Google Search Console (GSC) and organic search data - clicks, impressions, CTR, average position. Tests whether a change is beyond normal day-to-day variation, gives intervals for a change in clicks or CTR, finds when a step started, tests many segments at once and sets alerts against a seasonal baseline. The unit is the day, weekdays are matched, CTR is resampled by day not by impression. Use before calling any search change significant, real, a drop or a spike - for example when the user says impressions dropped, clicks fell, organic traffic is down or rankings slipped, or asks whether a dip is just noise - or when choosing a test for daily search data.
---

# Statistics for search data

Daily search data breaks the textbook assumptions. Impressions are not independent: a query's impressions rise and
fall together. Days differ by weekday. A single viral day can be larger than a month's change. Choose methods that
respect this, or a test calls noise a finding.

The Web Data Toolkit implements every method below in `toolkit/stats.py` (standard library only, seeded, so the
same data gives the same answer). The function names are given so you can run them rather than reimplement them.

## Rules that hold for every test

- **The unit is the day.** Compare days with days. Never treat each impression or click as an observation.
- **Match weekdays.** Shuffle or resample within each weekday, so Mondays are compared with Mondays. A period that
  starts on a different weekday otherwise looks like a change.
- **Per day, over the days with data.** Divide by the days each table actually has, not the calendar length.
- **State the level and the p-value.** Write "beyond normal day-to-day variation (p=0.003 < 0.05)", never just
  "significant". The level is the user's (default 0.05). Do not pick a different one after seeing the data.
- **Size is not significance.** Report the change and its interval with every p-value. A certain change of 0.4% is
  small. An uncertain change of 30% is uncertain.
- **Not significant is not no change.** Say the change is within normal variation for this range and that a longer
  range may show a small real change.
- **No invented thresholds.** A "big enough" bar is the user's to set. Report effect, interval and p.

## Which method for which question

| Question | Method | Toolkit |
|---|---|---|
| Did daily clicks change between two periods? | Permutation test on the difference in daily means, labels shuffled within weekdays | `permutation_test(a, b, days_a, days_b)` |
| By how much, with what uncertainty? | Bootstrap interval for the difference and the % change, days resampled within weekdays | `bootstrap_diff` |
| Did CTR (or any ratio of sums) change? | Cluster bootstrap: whole days resampled, clicks and impressions of a day kept together. p from resamples crossing zero | `bootstrap_ratio(clicks_a, impr_a, clicks_b, impr_b, ...)` |
| Is a group of days lower or higher, robust to one spike? | Rank test within weekdays: each day ranked among its weekday, a spike counts as one rank | `stratified_rank_test` |
| When did a step start? | Split scored on ranks (Pettitt), weekday-preserving permutation p, levels as medians | `change_point(values, days)` |
| Which of many segments changed? | Test each, then adjust with Holm. Report adjusted p | `holm(pvals)` |
| Are the recent days unusual for this time of year? | Expected value per day: same weekday over the baseline weeks, scaled by how those weeks moved a year earlier. Alert only on the user's size threshold and a test | `toolkit/monitor.py` `alerts` |
| Did a release, test or update change anything? | The days after against the same number of days before, weekday-matched and tested, overlapping events flagged | `toolkit/monitor.py` `event_impact` |

## Methods to avoid and why

- **Two-proportion z test on CTR for decisions.** It treats every impression as independent, so it reports far more
  certainty than the data has. `two_proportion` exists for reference only. Use the cluster bootstrap.
- **A t-test on daily clicks without weekday matching.** Weekday swings inflate the variance and shift the mean
  when the periods start on different weekdays.
- **Mean-based change point.** A split chosen by the difference in means moves to a single extreme day. On the
  toolkit's demo data a 300-click day put the step a week early ("57.9 -> 11.4") until the split was scored on ranks.
- **Excluding outlier days silently.** Show the figure with and without them. Exclude them only when the cause is
  named.
- **Average position across segments by averaging averages.** Sum the position sums and divide by summed
  impressions. See the search-console-data skill.

## Reading a result

| Output | Say |
|---|---|
| p below the level, interval excludes zero | The change is beyond normal day-to-day variation: give the size and interval |
| p above the level | Within normal day-to-day variation for this range. Not proof of no change |
| Change point with an event within a few days | The step and the event coincide. Timing, not cause |
| Segment significant before adjustment, not after Holm | Not shown once several segments are tested. Say how many were tested |
| Fewer than 7 days in a period | No test. Say so and suggest a longer range |

Tests establish whether a change is larger than the data's own noise. They never establish why. For causes, use the
seo-diagnosis skill: a cause needs evidence such as the pages that moved inside an update window and not before it.
