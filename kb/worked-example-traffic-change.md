# Worked example: "Why did our clicks drop in November?"

The data is synthetic, from the history in `tests/test_playbooks.py`, so every number can be checked by hand. The site
has two page groups with one page each (`depth1` and `depth2`), a brand query, a non-brand query and anonymised
queries. The depth1 page's clicks fall from 10 to 4 a day from 10 Nov, inside the November core update window. A
one-day spike of 300 clicks sits on 20 Oct.

## 1. Route and run

The question is "why did clicks change", so the playbook is `traffic_change`:

```
python3 -m toolkit.run ask traffic_change --start 2026-11-03 --end 2026-11-30
```

## 2. The playbook's findings

From FINDINGS.md, shortened. The numbers and their order are as written.

1. Clicks per day 25.71 -> 10.5 (-59.2%); impressions per day 171.4 -> 150.0; CTR 0.15 -> 0.07; average position 4.0 -> 4.0. _(overview)_
2. cross-check: url-table clicks differ from site-table clicks by 0.0% (tolerance 1.0%) - ok. _(overview)_
3. By query class: non-brand -15.21/day (100% of the change); anonymised 0; brand 0. _(query_classes)_
4. By page segment: depth1 -15.21/day (100% of the change); depth2 0. _(contribution)_
5. Of the click change (-15.21/day), -3.66 from impressions and -11.55 from click rate (24% / 76%); this split
   includes the spike day, which also added impressions. _(contribution)_
6. CTR 0.1500 -> 0.0700 (-0.0800): -0.0010 from position mix, -0.0790 from click rate at the same position, +0.0000
   from the anonymised group. _(ctr_drivers)_
7. Distinct pages with impressions 3 -> 2 (-33.3%): the spike page existed only in October. _(reach)_
8. Outlier day in the comparison period: 2026-10-20 (315 clicks, robust z 22.34). _(outlier_days)_
9. Sensitivity: without that day the change is -30.0% (with it -59.2%). _(overview --exclude)_
10. Google updates overlapping the periods: spam 24 Sep-8 Oct; core 10-24 Nov; core 24 Nov-ongoing. _(config events)_
11. The same two periods last year changed by 0.0%. One earlier year cannot settle seasonality. _(overview, last year)_

Limits: reach compares distinct counts; update dates from the config are timing, not cause; all figures WEB, per day
over the days with data; impressions and position before mid-September 2025 not comparable (an industry-reported break).

## 3. A good answer

> **Clicks per day fell 30% (15.0 to 10.5), 3-30 November against the four weeks before, web search.** The headline
> -59% is inflated by one spike day in the earlier period (20 Oct, 315 clicks). Without it the fall is 30%. Unless we
> know what caused that spike, 30% is the fair figure.
>
> - The whole fall is non-brand and on one page group (`depth1`). Brand and other pages are flat.
> - It is all click rate, not impressions: without the spike day the fall is -4.5 clicks a day, all of it from click
>   rate, with impressions unchanged (`run contribution --exclude 2026-10-20`). The pages are still shown but chosen
>   less. Position is unchanged.
> - It lines up with the November core update (10-24 Nov). That is timing only. `update_impact` shows whether the
>   pages that fell moved inside that window and not before.
> - Last year the same weeks did not change, but one year cannot rule seasonality in or out.
>
> Limits: web only. Per day over days with data. Update dates are from the config, to check against Google's Search
> Status Dashboard with `events sync`.

## 4. A bad answer and what is wrong with it

> "Traffic dropped 59% because of the November core update, which hit our depth1 pages. Rankings fell."

| Claim | Problem |
|---|---|
| "59%" | the spike day in the comparison period inflates it. The sensitivity check gives 30% |
| "because of the core update" | timing only. No evidence yet that the pages moved inside the window and not before |
| "rankings fell" | average position is unchanged. Without the spike the whole loss is click rate |
| no search type, dates or limits | the reader cannot tell what was compared |

## 5. Next step the analyst should offer

`python3 -m toolkit.run ask update_impact --start 2026-10-01 --end 2026-11-30` - on this data it shows the depth1
page losing 6 clicks a day inside the core window against the same number of days just before it. The weekly
trend shows the step in the week the window opens. Only then is "the fall starts inside the update window" a fair
statement. It is still not proof of cause.
