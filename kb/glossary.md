# Glossary

| Term | Meaning here |
|---|---|
| **Per day** | a total divided by the number of days that have data in the table the report reads. Periods are always compared per day. |
| **Previous period** | the same number of days immediately before the current period. |
| **Year over year (yoy)** | the same dates 364 days earlier, so both periods have the same mix of weekdays. |
| **Search type** | WEB, IMAGE, VIDEO, NEWS, DISCOVER or GOOGLE_NEWS. One per figure, stated on it. Default WEB. |
| **Site table / URL table** | the property-level and URL-level aggregations. Clicks agree within about 1%; impressions differ by several percent. |
| **Cross-check** | clicks per day from both tables compared; a gap above the tolerance means check the data before reporting. |
| **Average position** | `1 + SUM(sum_position) / SUM(impressions)`; lower is higher on the page. |
| **Anonymised queries** | rows Google hides for privacy; kept in totals, a separate class in query breakdowns. |
| **Query class** | brand (matches the config's brand pattern, case-insensitive), non-brand, or anonymised. |
| **Segment** | a group of pages by URL pattern from the config; the first matching pattern wins. |
| **Contribution / share of the change** | a segment's change per day as a percentage of the total change per day. |
| **From impressions / from click rate** | the click change split into the part explained by impressions at the old click rate and the part explained by the change in click rate. They add up to the change. |
| **Reach** | distinct pages and distinct real queries with impressions in a period. Flat impressions can hide falling reach. |
| **Outlier day** | a day whose clicks are more than 4 scaled median absolute deviations from the period's median. |
| **Sensitivity** | the same comparison with the outlier days left out, shown next to the figure with them. |
| **Update window** | a Google update's rollout dates (from the config), compared with the same number of days just before it. Timing only. |
| **Seasonality index** | the same window in each year, indexed to its own first full week = 100. Needs three full years. |
| **Known period** | a past period whose totals were recorded; `check` re-runs it and flags any change. |
| **Known break** | a date after which a measure is not comparable with before (for example position, October 2025). |
| **Playbook** | a fixed sequence of reports with fixed logic that answers one kind of question and writes findings and limits. |
