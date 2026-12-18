# Known breaks in the Search Console series

Source: Google, "Data anomalies in Search Console", https://support.google.com/webmasters/answer/6211453.
**Read on 18 Dec 2026.** Google keeps only recent entries on that page. Read it again before comparing periods and
update this file with the new read-on date.

## Confirmed by Google

| Dates | Report | What happened | Effect on analysis |
|---|---|---|---|
| 13 May 2025 - 27 Apr 2026 | Performance | Logging error. Impressions misreported. Posted 3 Apr 2026, resolved | Impressions, CTR and average position not comparable across this window. Clicks not affected |
| 28 Feb and 1 Mar 2026 | Bulk export | Both days missing for some properties. Google says the data will not be recovered | Check the export has both days before any per-day figure |
| 16 - 27 Apr 2026 | Search appearance | Logging error. No impressions or clicks for Job listing and Job details | Exclude these appearance types for the window |
| 7 - 8 May 2026 | Discover | Logging error. Discover clicks and impressions decreased | Discover figures low on these days |
| 7 May 2026 onwards | Performance, FAQ rich results | FAQ rich results no longer appear in Google Search | FAQ impressions drop. Not a site fault |
| 21 May 2026 | Discover | Logging error. Discover clicks and impressions decreased | Discover figures low on this day |
| 24 Jun 2026 | Discover, Generative AI in Discover | Logging error. Discover clicks and impressions decreased. Generative AI impressions decreased | Discover figures low on this day |
| 13 Aug 2026 | Discover, Generative AI in Discover | Logging error. Discover clicks and impressions decreased. Generative AI impressions decreased | Discover figures low on this day |
| 13 - 17 Aug 2026 | Generative AI in Search | Logging error. Generative AI impressions decreased. Google restored the data on 21 Aug | Re-import these days if pulled before 21 Aug 2026 |
| 9 - 11 Nov 2026 | Generative AI in Search | Logging error. Generative AI impressions decreased | Generative AI impressions low on these days |
| 5 Dec 2026 onwards | Performance, branded filter | Branded query classification made more precise. Branded clicks and impressions can fall | Affects Search Console's own branded filter only, not this toolkit's brand pattern |

Google states that each logging error affects data logging only, not Search itself.

## Reported by industry, not confirmed by Google

| Dates | What | Status |
|---|---|---|
| About 8 to 12 Sep 2025 | Google stopped honouring the `num=100` results parameter. Industry analyses report fewer impressions, mainly on desktop, with a better average position. They read it as rank-tracker impressions leaving the data | Google has not confirmed it. Source: https://searchengineland.com/google-num100-impact-data-462231. Not verified: the page returned 403 to this fetch. A search summary of Search Engine Land's coverage gave about 12 Sep 2025. The 8 Sep start is not verified |

Treat impressions and average position from before mid September 2025 as not comparable with later dates. Say that
the break is industry-reported when you cite it.

## Site changes

Migrations, status-code changes, removed pages and tracking changes shift page and query counts from their date.
Record them in the config (`site_events`, `known_breaks`) and state them next to any trend that crosses them.
