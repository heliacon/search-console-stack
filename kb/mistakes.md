# Analysis mistakes, and what to do instead

Each of these happened in a real analysis session or a code review. Check a conclusion against this list before
giving it.

| Mistake | What went wrong | Do instead |
|---|---|---|
| **Seasonality from one year** | "Last year's same weeks barely moved, so this is not seasonal" - one earlier year; a third year showed the opposite shape. | Index the same window in three years. With fewer than three full years, say seasonality cannot be settled. |
| **Update timing as cause** | A fall that started after a core update was called "the update's impact". | Run `update_impact`: show which pages and queries moved inside the rollout window and whether they moved before it. Otherwise call it timing. |
| **Visibility called unchanged without checking** | "Impressions are flat, so visibility held" - distinct pages and queries with impressions had fallen sharply. | Run `reach` before any statement about visibility. |
| **Switching to own SQL silently** | The analysis moved from the named reports to hand-written queries without saying so. | Use the playbook or named report; if you must write SQL, say so at that point and save it with a header. |
| **Spike days left in** | A few spike days in the earlier period made the fall look several points larger than it was. | Run `outlier_days`; show the change with and without the outliers; exclude them only when the cause is named. |
| **Mixing search types** | Some figures were web-only and others all types, then compared. | One search type per answer, stated on every figure. |
| **Calendar-date year over year** | 1 Jan-30 Sep compared with 1 Jan-30 Sep a year earlier: a different weekday mix. | Compare the same dates 364 days back (`--compare yoy`). |
| **Per-day values over calendar days** | The export lags 2-3 days; dividing by calendar days understated the latest period by about 10%. | Divide by the days that have data (the toolkit does, and says so in a note). |
| **Weeks by week number** | `%Y-%W` split the week across 31 Dec / 1 Jan into two half-weeks. | Group weeks by their Monday. |
| **"Position 11-20" missed 10.5** | `BETWEEN 11 AND 20` dropped average positions between 10 and 11. | Use `> 10 AND <= 20` for fractional averages. |
| **Footprint totals without anonymised rows** | Filtering anonymised queries out of the whole query also removed their clicks and pages. | Keep them in totals; drop them only inside the distinct-query count. |
| **Several pages on a query called cannibalisation** | Co-occurrence was reported as competition. | Treat it as "shared queries"; call it cannibalisation only when the pages' positions move against each other over time. |
| **Thresholds invented after the fact** | A change was called "significant" or "not meaningful" against a bar nobody set. | Rank the parts and give their shares; say what the evidence reaches. |
| **Old numbers silently replaced** | A known period's totals changed after a re-import and the new figures were reported as if comparable. | Run `check` first; if a known period changed, find out why before reporting. |
