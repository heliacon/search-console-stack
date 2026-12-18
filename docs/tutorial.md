# Tutorial: diagnose a drop

This tutorial uses the demo data, so you can check every number. It takes about 15 minutes. It shows the order
that stops the common wrong conclusions: check the data, find the outliers, split the change and find where and when.
Only then look at Google updates.

## What is in the demo

`python3 -m toolkit.demo` writes a made-up history for `sc-domain:example.com` from 1 November 2024 to
30 November 2026. Web search, desktop, United Kingdom only.

| Item | Every day | Except |
|---|---|---|
| Page `/a` | 10 clicks, 100 impressions, position 4 | 4 clicks a day from 10 November 2026 |
| Page `/a/b` | 5 clicks, 50 impressions, position 4 | |
| Brand query `acme shoes` | 4 clicks, 20 impressions | |
| Page and query `spike` | nothing | 300 clicks, 600 impressions on 20 October 2026 |

The true story: page `/a` lost 6 clicks a day from 10 November at the same position. One odd day
in October makes the before look bigger than it was. The steps below find that story without knowing it.

```
python3 -m toolkit.demo
```

All the commands below add `--config demo/config.json`. It is left out here to keep the lines short.

## Step 1: check the data

```
python3 -m toolkit.run run overview --start 2026-11-03 --end 2026-11-30
```

```
note: cross-check: url-table clicks differ from site-table clicks by 0.0% (tolerance 1.0%) - ok
```

Search Console has a site table and a page table. They aggregate differently, so on a real site they rarely match
exactly. A gap above 1% says something may be wrong with the pull. Check this before anything else.

## Step 2: ask why clicks changed

```
python3 -m toolkit.run ask traffic_change --start 2026-11-03 --end 2026-11-30
```

The comparison period is the 28 days before: 6 October to 2 November. The findings that matter here:

```
1. Clicks per day 25.71 -> 10.5 (-59.2%) ...
5. Of the click change (-15.21/day), -3.66 comes from impressions and -11.55 from click rate (24% / 76%).
8. Outlier days in the comparison period: 2026-10-20 (315 clicks, robust z 22.34).
9. Sensitivity: without those outlier days the change is -30.0% (with them -59.2%).
10. Google updates overlapping the two periods: spam 2026-09-24..2026-10-08; core 2026-11-10..2026-11-24; ...
```

Three things to take from this:

- **Half the headline fall is one day.** The real fall is 15 to 10.5 clicks a day, -30.0%. Do not exclude the day
  from the final figures until you know its cause. The playbook shows both.
- **Most of the change is click rate, not impressions.** Fewer clicks from the same searches.
- **A core update overlaps.** That is timing. It says nothing yet about cause.

## Step 3: explain the odd day

```
python3 -m toolkit.run run outlier_drivers --day 2026-10-20 \
  --start 2026-10-06 --end 2026-11-02
```

```
day 2026-10-20  page  https://example.com/spike  300.0  0.0  300.0 ...
```

One page and one query explain the whole day. On a real site this is the moment to ask what happened: a newsletter,
a social post, a bot. Record the answer with `event add` so the next analysis knows.

## Step 4: drill down with statistics

```
python3 -m toolkit.run ask diagnose --start 2026-11-10 --end 2026-11-30
```

`diagnose` goes one level deeper only where a test says the change is real. The findings, shortened:

```
1. Level 0 - did clicks change? 29.3 -> 9.0 clicks/day ... beyond normal day-to-day variation (p=0.000 < 0.05)
3. Level 0 - outlier days: 2026-10-20 (315 clicks, robust z 16.76). Without them: 15.0 -> 9.0 clicks/day (-40.0%
4. Level 1 - through what? ... mostly click rate. Next: ranking or presentation.
5. Level 2b - ranking or presentation? CTR 0.1640 -> 0.0600 (-0.1040): -0.0013 from position mix ...,
   -0.1027 from click rate at the same position ...
9. Level 3 - inside depth1 without the outlier days (2026-10-20): pages https://example.com/a -6; queries q -6.
10. Level 4 - when? The strongest step is on 2026-11-10 (15.0 -> 9.0 clicks/day, medians, p=0.000).
   Events within 3 days: google core update (2026-11-10..2026-11-24).
```

- **Level 0** gives the change with the spike day and without it: -69.3% with, -40.0% without. Its robust z
  differs from step 2's because diagnose compares a 21-day window, not 28 days.
- **Level 2b** answers the question people get wrong most often. Position did not move, so the fall is click rate
  at the same position: titles, snippets, SERP features or intent. It is not a ranking loss.
- **Level 3** names the pages twice. With the spike day, the spike page leads. Without it, page `/a` is the whole
  change.
- **Level 4** finds the day the step starts. It works on ranks and medians, so the October spike does not pull it.

## Step 5: test the update timing

```
python3 -m toolkit.run ask update_impact --start 2026-10-01 --end 2026-11-30
```

```
3. core update 2026-11-10..2026-11-24 [overlaps core 2026-11-24: the two cannot be separated]:
   clicks per day -6.00 against the 2026-10-26..2026-11-09 days before; ...
   top pages: https://example.com/a -6; https://example.com/a/b +0.
```

Page `/a` moved inside the update window and not in the days before it. That is the evidence timing needs. It is
still not proof of cause: anything else that changed on 10 November would look the same. The finding also says when
two updates overlap and cannot be separated.

The `update_drivers` report adds a control period for each page. Its scatter chart puts a page that moved only
inside the window on the vertical line.

## Step 6: see it

```
python3 -m toolkit.run render runs/<the folder after saved: in step 4>
```

`report.html` has the findings and limits first, then a chart and a table for each report, each titled by the question
it answers: a waterfall for the segments, the daily clicks against the comparison period with a strip of every day
(the spike marked off the scale), bars for the CTR parts and one panel per segment for the daily trend. Beside each
chart, `chart.csv` and `chart.vl.json` hold its data and a Vega-Lite spec, to draw it again in another tool. The page makes no external requests.

## Step 7: keep the numbers honest over time

Record a closed period, then check it before you report again:

```
python3 -m toolkit.run record --start 2026-10-01 --end 2026-10-31 --label "October 2026"
python3 -m toolkit.run check
```

```
ok      October 2026 (WEB): recorded {... 'clicks': 765, 'impressions': 5250 ...}
```

765 is 31 days of 15 clicks plus the 300 on the spike day. If a re-import or a revised export ever changes a
recorded period, `check` says so before you report a number that moved under you.

## What the steps found

| Question | Answer | From |
|---|---|---|
| Is the data sound? | Yes, the two tables agree | Step 1 |
| How big is the fall? | -30.0% without the October spike, -59.2% with it | Step 2 |
| Impressions or click rate? | Mostly click rate | Steps 2 and 4 |
| Ranking or presentation? | Presentation: click rate fell at the same position | Step 4 |
| Where? | Page `/a`, once the spike day is left out | Steps 4 and 5 |
| When? | 10 November 2026 | Step 4 |
| A Google update? | It coincides. Timing only, not cause | Step 5 |

On your own data, run the same steps in the same order. [prompts.md](prompts.md) has a prompt for each one if you
work with an agent.
