"""Analysis playbooks. A question maps to a fixed sequence of reports and fixed logic, so the same question gets the
same analysis and the same structured findings every time. Each finding carries its numbers and the report it came
from. Limits are listed next to the findings. The logic only describes and ranks, largest first. It applies no
invented thresholds and it never claims a cause from timing.

  python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28 [--compare previous|yoy]
  python3 -m toolkit.run ask update_impact --start 2026-10-01 --end 2026-12-14
  python3 -m toolkit.run ask yoy_health --start 2026-09-01 --end 2026-11-30
  python3 -m toolkit.run ask visibility --start 2026-11-01 --end 2026-11-28
"""
import datetime as dt

from .reports import calendar_days


def _against(start, end, compare, cfg):
    """The comparison named with its dates, for findings titles: the answer contract needs both periods' dates."""
    from .reports import periods
    _, (first, last) = periods(start, end, compare, cfg)
    name = "the same weekdays last year" if compare == "yoy" else "the previous period"
    return f"{name} {first}..{last}"

PLAYBOOKS = {
    "diagnose": "Top-down drill: did clicks really change (tested, weekday-matched)? Through impressions or click rate? Why on "
                "that route? Where (segments tested and Holm-adjusted, then inside the largest)? When (change point and events)? "
                "Seasonal? Goes deeper only where the data shows a real change.",
    "traffic_change": "Why did clicks go up or down? Headline, brand vs non-brand, page segments, impressions vs click "
                      "rate, reach, outlier days (with a sensitivity check), Google updates in the window, last year's same change.",
    "update_impact": "Did a Google update coincide with a change? Weekly trend with update markers, each update window "
                     "against the days before it (segments and top pages), outlier days. Timing only, never cause.",
    "yoy_health": "How are we doing against last year? Weekday-aligned year over year, the monthly series, brand split, "
                  "segments, and seasonality across years (needs three years to say anything).",
    "visibility": "Are we showing for fewer pages and searches? Reach by segment against the previous period and last year, "
                  "with impressions by segment.",
}
# The fixed reports each playbook runs, used for cost estimates. A compare of None means the playbook's --compare.
STEPS = {
    "diagnose": [("daily_both", None), ("contribution", None), ("query_classes", None), ("reach", None), ("ctr_drivers", None),
                 ("devices", None), ("appearance", None), ("daily_segments", None), ("overview", "previous")],
    "traffic_change": [("overview", None), ("query_classes", None), ("contribution", None), ("ctr_drivers", None),
                       ("reach", None), ("outlier_days", "previous"), ("overview", "previous")],
    "update_impact": [("weekly", "previous"), ("update_windows", "previous"), ("update_drivers", "previous"), ("outlier_days", "previous")],
    "yoy_health": [("overview", "yoy"), ("yoy_monthly", "yoy"), ("query_classes", "yoy"), ("contribution", "yoy"), ("seasonality", "previous")],
    "visibility": [("reach", "previous"), ("reach", "yoy"), ("page_lifecycle", "previous"), ("contribution", "previous")],
}
# How an agent routes a user's question. The first match is the playbook to run.
QUESTIONS = {
    "diagnose": ["is this change real", "drill down into why traffic changed", "where exactly did we lose", "when did it start"],
    "traffic_change": ["why did traffic/clicks drop", "what drove the change", "why are we down", "what happened last month"],
    "update_impact": ["did the core update hit us", "was it a Google update", "what changed during the update"],
    "yoy_health": ["how are we doing vs last year", "year over year", "is it seasonal"],
    "visibility": ["are we showing for fewer pages", "is our footprint shrinking", "are we losing rankings breadth"],
}


def _pct(now, before):
    return round(100 * (now - before) / before, 1) if before else None


def _f(value):
    return None if value in (None, "") else float(value)


class Findings:
    def __init__(self, title):
        self.title, self.items, self.limits, self.sources = title, [], [], []

    def add(self, text, source):
        self.items.append((text, source))

    def limit(self, text):
        if text not in self.limits:
            self.limits.append(text)

    def markdown(self):
        lines = [f"# {self.title}", ""]
        lines += [f"{number}. {text}  \n   _source: {source}_" for number, (text, source) in enumerate(self.items, 1)]
        lines += ["", "## Limits", ""] + [f"- {limit}" for limit in self.limits]
        lines += ["", "## Runs", ""] + [f"- {folder}" for folder in self.sources]
        return "\n".join(lines) + "\n"


def run_playbook(name, ctx):
    """ctx holds run(report, start, end, compare="previous", exclude=(), **opts), which returns a result dict with
    rows, notes and folder. It also holds start, end, compare, search_type and cfg. Returns Findings."""
    return {"traffic_change": traffic_change, "update_impact": update_impact, "yoy_health": yoy_health,
            "visibility": visibility, "diagnose": diagnose}[name](ctx)


def _headline(findings, result, source):
    site = next((row for row in result["rows"] if row.get("source_table") == "searchdata_site_impression"), None)
    if not site:
        findings.add("no site-table data in this window", source)
        return None
    findings.add(f"Clicks per day {site['clicks_per_day_prev']} -> {site['clicks_per_day_now']} "
                 f"({site['clicks_change_pct']}%); impressions per day {site['impressions_per_day_prev']} -> "
                 f"{site['impressions_per_day_now']}; CTR {site['ctr_prev']} -> {site['ctr_now']}; average position "
                 f"{site['position_prev']} -> {site['position_now']} (lower is higher on the page).", source)
    for note in result["notes"]:
        if note.startswith("cross-check"):
            findings.add(note, source)
    return site


def _ranked(findings, result, key, label, source):
    rows = sorted(result["rows"], key=lambda row: abs(_f(row["clicks_change_per_day"]) or 0), reverse=True)
    parts = [f"{row[key]} {row['clicks_change_per_day']:+g}/day ({row['share_of_total_change_pct']}% of the change)" for row in rows]
    if parts:
        findings.add(f"By {label}, largest first: " + "; ".join(parts) + ".", source)
    return rows


def traffic_change(ctx):
    start, end, compare = ctx["start"], ctx["end"], ctx["compare"]
    findings = Findings(f"Why clicks changed: {start}..{end} against {_against(start, end, compare, ctx['cfg'])} "
                        f"(search type {ctx['search_type']})")
    overview = ctx["run"]("overview", start, end, compare)
    findings.sources.append(overview["folder"])
    site = _headline(findings, overview, "overview")
    if site is None:
        return findings
    query_classes = ctx["run"]("query_classes", start, end, compare)
    findings.sources.append(query_classes["folder"])
    _ranked(findings, query_classes, "query_class", "query class", "query_classes")
    if not ctx["cfg"].get("query_classes", {}).get("brand_regex"):
        findings.limit("no brand pattern in the config: brand queries are counted as non-brand")
    contribution = ctx["run"]("contribution", start, end, compare)
    findings.sources.append(contribution["folder"])
    rows = _ranked(findings, contribution, "segment", "page segment", "contribution")
    from_impressions = sum(_f(row["from_impressions"]) or 0 for row in rows)
    from_click_rate = sum(_f(row["from_click_rate"]) or 0 for row in rows)
    total_change = from_impressions + from_click_rate
    if total_change:
        findings.add(f"Of the click change ({total_change:+.2f}/day), {from_impressions:+.2f} comes from impressions and {from_click_rate:+.2f} from click rate "
                     f"({round(100 * from_impressions / total_change)}% / {round(100 * from_click_rate / total_change)}%).", "contribution")
    ctr_drivers = ctx["run"]("ctr_drivers", start, end, compare)
    findings.sources.append(ctr_drivers["folder"])
    if ctr_drivers["notes"]:
        findings.add(ctr_drivers["notes"][0] + ". By position bucket: " + "; ".join(
            f"{row['bucket']} CTR {row['ctr_prev']} -> {row['ctr_now']} (share of impressions {row['impression_share_prev']} -> {row['impression_share_now']})"
            for row in ctr_drivers["rows"]) + ".", "ctr_drivers")
    reach = ctx["run"]("reach", start, end, compare)
    findings.sources.append(reach["folder"])
    pages_now = sum(int(row["pages_now"]) for row in reach["rows"])
    pages_prev = sum(int(row["pages_prev"]) for row in reach["rows"])
    findings.add(f"Distinct pages with impressions: {pages_prev} -> {pages_now} ({_pct(pages_now, pages_prev)}%). Per segment: " +
                 "; ".join(f"{row['segment']} pages {row['pages_change_pct']}%, queries {row['queries_change_pct']}%" for row in reach["rows"]) + ".", "reach")
    findings.limit("reach compares distinct counts; a period with fewer days of data shows fewer distinct pages and queries")
    outlier_days = []
    for label, (window_start, window_end) in (("current", (start, end)), ("comparison", tuple(overview["windows"][0]["comparison"]))):
        outliers = ctx["run"]("outlier_days", window_start, window_end)
        findings.sources.append(outliers["folder"])
        days = [row for row in outliers["rows"] if str(row["outlier"]) in ("True", "true", "1")]
        outlier_days += [row["day"] for row in days]
        if days:
            findings.add(f"Outlier days in the {label} period: " + "; ".join(f"{row['day']} ({row['clicks']} clicks, robust z {row['robust_z']}"
                         + (f", {row['events']}" if row["events"] else "") + ")" for row in days) + ".", "outlier_days")
    if outlier_days:
        sensitivity = ctx["run"]("overview", start, end, compare, exclude=outlier_days)
        findings.sources.append(sensitivity["folder"])
        site_without_outliers = next((row for row in sensitivity["rows"] if row.get("source_table") == "searchdata_site_impression"), None)
        if site_without_outliers:
            findings.add(f"Sensitivity: without those outlier days the change is {site_without_outliers['clicks_change_pct']}% (with them "
                         f"{site['clicks_change_pct']}%). Exclude them in the final figures only if the cause is named.", "overview --exclude")
    else:
        findings.add("No outlier days in either period.", "outlier_days")
    updates = [update for update in ctx["cfg"].get("events", {}).get("google", [])
               if update["start"] <= end and (update.get("end") or "9999") >= overview["windows"][0]["comparison"][0]
               and (update.get("type") == "discover") == (ctx["search_type"] == "DISCOVER")]
    if updates:
        findings.add("Google updates overlapping the two periods: " + "; ".join(f"{update['type']} {update['start']}..{update.get('end') or 'ongoing'}" for update in updates)
                     + ". Run the update_impact playbook to see what moved inside each window.", "config events")
        findings.limit("Google update dates come from the config: run `events sync` to check them against the Search Status Dashboard; overlap is timing, not cause")
    if compare == "previous":
        last_year_end = (dt.date.fromisoformat(end) - dt.timedelta(days=364)).isoformat()
        try:
            last_year = ctx["run"]("overview", (dt.date.fromisoformat(start) - dt.timedelta(days=364)).isoformat(), last_year_end, "previous")
            findings.sources.append(last_year["folder"])
            last_year_site = next((row for row in last_year["rows"] if row.get("source_table") == "searchdata_site_impression"), None)
            if last_year_site:
                findings.add(f"The same two periods last year changed by {last_year_site['clicks_change_pct']}% (this year "
                             f"{site['clicks_change_pct']}%). One earlier year cannot settle seasonality; run yoy_health with 3 years.", "overview (last year)")
        except SystemExit as error:
            findings.add(f"No comparison with last year: {error}", "overview (last year)")
    findings.limit(f"all figures are search type {ctx['search_type']}, per day over the days with data")
    for note in overview["notes"]:
        if not note.startswith("cross-check"):
            findings.limit(note)
    for known_break in ctx["cfg"].get("known_breaks", []):
        if known_break["date"] <= end:
            findings.limit(f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}")
    return findings


def update_impact(ctx):
    start, end = ctx["start"], ctx["end"]
    findings = Findings(f"Google updates and traffic: {start}..{end} (search type {ctx['search_type']})")
    weekly = ctx["run"]("weekly", start, end)
    findings.sources.append(weekly["folder"])
    marked = [row for row in weekly["rows"] if row.get("events")]
    findings.add(f"{len(weekly['rows'])} weeks; {len(marked)} with a Google update or site event. Clicks per day by week: " +
                 "; ".join(f"{row['week_start']} {row['clicks_per_day']}" + (" [" + row["events"] + "]" if row.get("events") else "") for row in weekly["rows"]) + ".", "weekly")
    try:
        update_windows = ctx["run"]("update_windows", start, end)
        findings.sources.append(update_windows["folder"])
        for window in update_windows["windows"]:
            if window.get("error"):
                findings.add(f"{window['label']}: not measured ({window['error']}).", "update_windows")
                continue
            segment_rows = [row for row in update_windows["rows"] if row.get("window") == window["label"] and row.get("level") == "segment"]
            total_change = sum(_f(row["clicks_change_per_day"]) or 0 for row in segment_rows)
            top_pages = [row for row in update_windows["rows"] if row.get("window") == window["label"] and row.get("level") == "page"][:5]
            findings.add(f"{window['label']}: clicks per day {total_change:+.2f} against the {window['comparison'][0]}..{window['comparison'][1]} days before; "
                         "segments: " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in segment_rows) +
                         "; top pages: " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in top_pages) + ".", "update_windows")
        for note in update_windows["notes"]:
            if "explain" in note or "no net change" in note:
                findings.add(note, "update_windows")
            elif "not measured" not in note:
                findings.limit(note)
    except SystemExit as error:
        findings.add(f"No update window: {error}", "update_windows")
    try:
        update_drivers = ctx["run"]("update_drivers", start, end)
        findings.sources.append(update_drivers["folder"])
        for window in [window for window in update_drivers["windows"] if window["label"].endswith("| inside")]:
            update_label = window["label"][: -len(" | inside")]
            control_label = update_label + " | control"
            if window.get("error"):
                findings.add(f"{update_label}: drivers not measured ({window['error']}).", "update_drivers")
                continue
            control_rows = {(row["level"], row["key"]): row for row in update_drivers["rows"] if row.get("window") == control_label}
            control_error = next((other.get("error") for other in update_drivers["windows"] if other["label"] == control_label), None)
            moved = []
            inside = [row for row in update_drivers["rows"] if row.get("window") == window["label"]]
            for row in [row for row in inside if row["level"] == "page"][:5] + [row for row in inside if row["level"] == "query"][:5]:
                control_row = control_rows.get((row["level"], row["key"]))
                before = "not measured" if control_error else (f"{control_row['clicks_change_per_day']:+g} before" if control_row else "not in the control's top movers")
                moved.append(f"{row['level']} {row['key']} {row['clicks_change_per_day']:+g} inside ({before})")
            findings.add(f"{update_label}: largest movers inside the window, with their change in the control (the days before against the days "
                         "before those): " + "; ".join(moved) + ".", "update_drivers")
        findings.limit("a mover that also moved in the control was already moving before the update; one that did not is the timing evidence, still not proof of cause")
    except SystemExit as error:
        findings.add(f"No update drivers: {error}", "update_drivers")
    outliers = ctx["run"]("outlier_days", start, end)
    findings.sources.append(outliers["folder"])
    days = [row for row in outliers["rows"] if str(row["outlier"]) in ("True", "true", "1")]
    findings.add("Outlier days: " + ("; ".join(f"{row['day']} ({row['clicks']} clicks{', ' + row['events'] if row['events'] else ''})" for row in days) or "none") + ".", "outlier_days")
    findings.limit("timing only: a change inside a rollout window does not show the update caused it; check which queries "
                   "and pages moved, and whether the same pages moved outside the window")
    findings.limit("Google update dates come from the config: run `events sync` to check them against the Search Status Dashboard")
    return findings


def yoy_health(ctx):
    start, end = ctx["start"], ctx["end"]
    findings = Findings(f"Year over year: {start}..{end} against {_against(start, end, 'yoy', ctx['cfg'])} (search type {ctx['search_type']})")
    overview = ctx["run"]("overview", start, end, "yoy")
    findings.sources.append(overview["folder"])
    _headline(findings, overview, "overview --compare yoy")
    monthly = ctx["run"]("yoy_monthly", start, end)
    findings.sources.append(monthly["folder"])
    findings.add("By month: " + ("; ".join(f"{row['window']} {row['clicks_change_pct']}%" for row in monthly["rows"]) or "none measured") + ".", "yoy_monthly")
    for window in monthly["windows"]:
        if window.get("error"):
            findings.add(f"{window['label']}: not compared ({window['error']}).", "yoy_monthly")
    for note in monthly["notes"]:
        if "not measured" not in note:
            findings.limit(note)
    query_classes = ctx["run"]("query_classes", start, end, "yoy")
    findings.sources.append(query_classes["folder"])
    _ranked(findings, query_classes, "query_class", "query class", "query_classes --compare yoy")
    contribution = ctx["run"]("contribution", start, end, "yoy")
    findings.sources.append(contribution["folder"])
    _ranked(findings, contribution, "segment", "page segment", "contribution --compare yoy")
    try:
        seasonality = ctx["run"]("seasonality", start, end, years=3)
        findings.sources.append(seasonality["folder"])
        complete_years = []
        # Only years whose window has data on every day count towards the three.
        for window in seasonality["windows"]:
            window_start, window_end = (dt.date.fromisoformat(day) for day in window["current"])
            # Named excluded days are not missing data.
            days_needed = calendar_days((window_start, window_end), ctx.get("exclude", []))
            if window["days_with_data"].get("searchdata_site_impression", {}).get("now", 0) >= days_needed:
                complete_years.append(window["label"])
            else:
                findings.limit(f"seasonality: {window['label']} ({window['current'][0]}..{window['current'][1]}) has missing days and is not counted")
        last_week = {year: [row for row in seasonality["rows"] if row["window"] == year][-1] for year in complete_years}
        if complete_years:
            findings.add("Seasonality (each year indexed to its first full week = 100, last week shown): " +
                         "; ".join(f"{year} {last_week[year]['index_to_first_full_week']}" for year in complete_years) + ".", "seasonality")
        if len(complete_years) < 3:
            findings.add(f"Only {len(complete_years)} year(s) with complete data in this window: seasonality cannot be settled (needs three).", "seasonality")
    except SystemExit as error:
        findings.add(f"No seasonality view: {error}", "seasonality")
    findings.limit("year over year uses the same dates 364 days back, so weekdays match")
    for known_break in ctx["cfg"].get("known_breaks", []):
        findings.limit(f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}")
    return findings


def visibility(ctx):
    start, end = ctx["start"], ctx["end"]
    findings = Findings(f"Visibility (distinct pages and queries with impressions): {start}..{end} (search type {ctx['search_type']})")
    for compare in ("previous", "yoy"):
        try:
            reach = ctx["run"]("reach", start, end, compare)
            findings.sources.append(reach["folder"])
        except SystemExit as error:
            findings.add(f"No {compare} comparison: {error}", "reach")
            continue
        pages_now = sum(int(row["pages_now"]) for row in reach["rows"])
        pages_prev = sum(int(row["pages_prev"]) for row in reach["rows"])
        findings.add(f"Against the {'previous period' if compare == 'previous' else 'same weekdays last year'}: pages with impressions "
                     f"{pages_prev} -> {pages_now} ({_pct(pages_now, pages_prev)}%); by segment: " +
                     "; ".join(f"{row['segment']} pages {row['pages_change_pct']}%, queries {row['queries_change_pct']}%" for row in reach["rows"]) + ".", f"reach --compare {compare}")
    lifecycle = ctx["run"]("page_lifecycle", start, end, "previous")
    findings.sources.append(lifecycle["folder"])
    findings.add("Pages by state against the previous period: " + "; ".join(
        f"{row['segment']} {row['state']} {row['pages']} ({row['clicks_change_per_day']:+g} clicks/day)" for row in lifecycle["rows"]) + ".", "page_lifecycle")
    contribution = ctx["run"]("contribution", start, end, "previous")
    findings.sources.append(contribution["folder"])
    findings.add("Impressions per day by segment (previous -> current): " +
                 "; ".join(f"{row['segment']} {row['impressions_per_day_prev']} -> {row['impressions_per_day_now']}" for row in contribution["rows"]) + ".", "contribution")
    findings.limit("flat impressions can hide a shrinking footprint, and a growing footprint can hide falling clicks")
    findings.limit("query counts are distinct within each segment and do not add up across segments")
    return findings


def _daily(rows, period):
    """Days, clicks, impressions and position sums of one period, in day order."""
    period_rows = sorted((row for row in rows if row["period"] == period), key=lambda row: row["day"])
    return ([row["day"] for row in period_rows], [row["clicks"] or 0 for row in period_rows],
            [row["impressions"] or 0 for row in period_rows], [row["position_sum"] or 0.0 for row in period_rows])


def _break_day(text, last=False):
    """A known break's date as a date. A month-only date such as 2025-09 means that month: its first day, or its last
    day when last is true."""
    if len(text) == 7:
        first = dt.date.fromisoformat(text + "-01")
        if not last:
            return first
        return (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return dt.date.fromisoformat(text)


def breaks_in(cfg, windows):
    """The config's known breaks that affect one comparison of the given (start, end) windows. A break with an end
    counts when it overlaps a window. A break without an end is a step change: it counts when it falls anywhere from
    the earliest start to the latest end, because the windows then sit on different sides of it."""
    starts = [dt.date.fromisoformat(window_start) for window_start, _ in windows]
    ends = [dt.date.fromisoformat(window_end) for _, window_end in windows]
    affected = []
    for known_break in cfg.get("known_breaks", []):
        first = _break_day(known_break["date"])
        if known_break.get("end"):
            last = _break_day(known_break["end"], last=True)
            hit = any(first <= window_end and last >= window_start for window_start, window_end in zip(starts, ends))
        else:
            hit = min(starts) < _break_day(known_break["date"], last=True) and first <= max(ends)
        if hit:
            affected.append(known_break)
    return affected


def _outlier_days(daily_rows, cfg):
    """Days far from their own period's median clicks (the outlier_days rule, robust z above 4), in both periods."""
    from .reports import derive_outliers
    flagged = []
    for period in ("prev", "now"):
        rows = [row for row in daily_rows if row["period"] == period]
        marked, _notes = derive_outliers(rows, cfg, None, None, None, None)
        flagged += [row for row in marked if row["outlier"]]
    return flagged


def _known_breaks(findings, cfg, start, end, comparison_start, comparison_end, compare):
    """Lists the known breaks that affect this diagnosis as limits: this year's two windows and, with the previous
    period, last year's two windows that level 5 compares. A break whose date cannot be read is named, not used."""
    readable, unreadable = [], []
    for known_break in cfg.get("known_breaks", []):
        try:
            _break_day(known_break["date"])
            if known_break.get("end"):
                _break_day(known_break["end"])
            readable.append(known_break)
        except ValueError:
            unreadable.append(known_break)
    year_earlier = lambda day: (dt.date.fromisoformat(day) - dt.timedelta(days=364)).isoformat()
    comparisons = [[(start, end), (comparison_start, comparison_end)]]
    if compare == "previous":
        comparisons.append([(year_earlier(start), year_earlier(end)), (year_earlier(comparison_start), year_earlier(comparison_end))])
    listed = []
    for windows in comparisons:
        listed += [known_break for known_break in breaks_in({"known_breaks": readable}, windows) if known_break not in listed]
    for known_break in listed:
        findings.limit(f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}")
    for known_break in unreadable:
        findings.limit(f"known break with an unreadable date ({known_break['date']}), not checked: {known_break.get('what', '')}")


def diagnose(ctx):
    """The top-down drill. Each level asks one question and tests it. It goes deeper only where the evidence shows a
    real change."""
    from . import stats as S
    from .reports import events_between
    start, end, compare = ctx["start"], ctx["end"], ctx["compare"]
    alpha = ctx["cfg"].get("stats", {}).get("alpha", 0.05)
    findings = Findings(f"Diagnosis: {start}..{end} against {_against(start, end, compare, ctx['cfg'])} "
                        f"(search type {ctx['search_type']}; significance level {alpha})")
    daily = ctx["run"]("daily_both", start, end, compare)
    findings.sources.append(daily["folder"])
    days_now, clicks_now, impressions_now, position_sums_now = _daily(daily["rows"], "now")
    days_prev, clicks_prev, impressions_prev, position_sums_prev = _daily(daily["rows"], "prev")
    if len(clicks_now) < 7 or len(clicks_prev) < 7:
        findings.add("Level 0: fewer than 7 days with data in a period: no test possible.", "daily_both")
        return findings
    clicks_test = S.permutation_test(clicks_now, clicks_prev, days_now, days_prev, n=10000)
    clicks_interval = S.bootstrap_diff(clicks_now, clicks_prev, days_now, days_prev)
    findings.add(f"Level 0 - did clicks change? {clicks_interval['base']:.1f} -> {clicks_interval['now']:.1f} clicks/day ({clicks_interval['pct']:+.1f}%, 95% interval "
                 f"{clicks_interval['pct_ci'][0]:+.1f}% to {clicks_interval['pct_ci'][1]:+.1f}%): {S.describe(clicks_test['p'], alpha)}; weekdays compared with the same weekdays.", "daily_both")
    ctr_interval = S.bootstrap_ratio(clicks_now, impressions_now, clicks_prev, impressions_prev, days_now, days_prev)
    position_interval = S.bootstrap_ratio(position_sums_now, impressions_now, position_sums_prev, impressions_prev, days_now, days_prev)
    impressions_test = S.permutation_test(impressions_now, impressions_prev, days_now, days_prev, n=10000)
    impressions_adjusted, impressions_base, _weights = S._adjusted(impressions_now, impressions_prev, S._strata(days_now), S._strata(days_prev))
    findings.add(f"Level 0 - the other headline measures: impressions {impressions_base:.0f} -> {impressions_adjusted:.0f}/day ({S.describe(impressions_test['p'], alpha)}); "
                 f"CTR {sum(clicks_prev) / sum(impressions_prev):.4f} -> {sum(clicks_now) / sum(impressions_now):.4f} (interval of the change {ctr_interval['ci'][0]:+.4f} to {ctr_interval['ci'][1]:+.4f}, p={ctr_interval['p']:.3f}); "
                 f"average position {sum(position_sums_prev) / sum(impressions_prev) + 1:.2f} -> {sum(position_sums_now) / sum(impressions_now) + 1:.2f} (p={position_interval['p']:.3f}; lower is higher on the page).", "daily_both")
    outlier_days = _outlier_days(daily["rows"], ctx["cfg"])
    if outlier_days:
        skipped = {row["day"] for row in outlier_days}
        kept_now = [(day, clicks) for day, clicks in zip(days_now, clicks_now) if day not in skipped]
        kept_prev = [(day, clicks) for day, clicks in zip(days_prev, clicks_prev) if day not in skipped]
        listing = "; ".join(f"{row['day']} ({row['clicks']} clicks, robust z {row['robust_z']})" for row in outlier_days)
        if len(kept_now) >= 7 and len(kept_prev) >= 7:
            without_test = S.permutation_test([c for _d, c in kept_now], [c for _d, c in kept_prev], [d for d, _c in kept_now], [d for d, _c in kept_prev], n=10000)
            without = S.bootstrap_diff([c for _d, c in kept_now], [c for _d, c in kept_prev], [d for d, _c in kept_now], [d for d, _c in kept_prev])
            findings.add(f"Level 0 - outlier days: {listing}. Without them: {without['base']:.1f} -> {without['now']:.1f} clicks/day ({without['pct']:+.1f}%, "
                         f"95% interval {without['pct_ci'][0]:+.1f}% to {without['pct_ci'][1]:+.1f}%): {S.describe(without_test['p'], alpha)}. "
                         "The levels below include them; level 3 also lists the pages without them.", "outlier days")
        else:
            findings.add(f"Level 0 - outlier days: {listing}. Too few days remain without them for a test.", "outlier days")
    comparison_start, comparison_end = daily["windows"][0]["comparison"]
    if clicks_test["p"] >= alpha:
        _known_breaks(findings, ctx["cfg"], start, end, comparison_start, comparison_end, compare)
        findings.add("Stopped at level 0: the change in clicks is within normal day-to-day variation, so there is nothing to explain yet. "
                     "Run again with a longer range, or `--compare yoy`.", "decision")
        findings.limit("not significant is not the same as no change: a real but small change can need a longer range to show")
        return findings
    contribution = ctx["run"]("contribution", start, end, compare)
    findings.sources.append(contribution["folder"])
    from_impressions = sum(row["from_impressions"] for row in contribution["rows"])
    from_click_rate = sum(row["from_click_rate"] for row in contribution["rows"])
    total_change = from_impressions + from_click_rate
    route = "impressions" if abs(from_impressions) >= abs(from_click_rate) else "click rate"
    findings.add(f"Level 1 - through what? Of {total_change:+.2f} clicks/day, {from_impressions:+.2f} from impressions and {from_click_rate:+.2f} from click rate: "
                 f"mostly {route}. Next: {'demand and visibility' if route == 'impressions' else 'ranking or presentation'}.", "contribution")
    if route == "impressions":
        query_classes = ctx["run"]("query_classes", start, end, compare)
        findings.sources.append(query_classes["folder"])
        _ranked(findings, query_classes, "query_class", "query class (level 2a)", "query_classes")
        reach = ctx["run"]("reach", start, end, compare)
        findings.sources.append(reach["folder"])
        pages_now = sum(int(row["pages_now"]) for row in reach["rows"])
        pages_prev = sum(int(row["pages_prev"]) for row in reach["rows"])
        findings.add(f"Level 2a - demand or visibility? Pages with impressions {pages_prev} -> {pages_now} ({_pct(pages_now, pages_prev)}%). Brand moving with non-brand points "
                     "to demand or tracking; non-brand alone and fewer pages point to visibility.", "reach")
    else:
        ctr_drivers = ctx["run"]("ctr_drivers", start, end, compare)
        findings.sources.append(ctr_drivers["folder"])
        if ctr_drivers["notes"]:
            findings.add("Level 2b - ranking or presentation? " + ctr_drivers["notes"][0] + ".", "ctr_drivers")
        devices = ctx["run"]("devices", start, end, compare)
        findings.sources.append(devices["folder"])
        findings.add("Level 2b - by device (a shift towards a device with a lower click rate lowers site CTR with no change on any device): " + "; ".join(
            f"{row['device']} impressions {row['impressions_per_day_prev']} -> {row['impressions_per_day_now']}/day, CTR {row['ctr_prev']:.4f} -> {row['ctr_now']:.4f}"
            for row in devices["rows"]) + ".", "devices")
        if ctx.get("engine", ctx["cfg"].get("engine")) == "bigquery":
            appearance = ctx["run"]("appearance", start, end, compare)
            findings.sources.append(appearance["folder"])
            top_appearances = [row for row in appearance["rows"] if row["appearance"] != "(all)"][:6]
            findings.add("Level 2b - by search appearance, largest click change first (rows overlap): " + ("; ".join(
                f"{row['appearance']} {row['clicks_change_per_day']:+g} clicks/day, share of impressions {row.get('impression_share_prev')} -> {row.get('impression_share_now')}"
                for row in top_appearances) or "no search appearance in either period") + ".", "appearance")
        else:
            findings.limit("search appearance (rich results) not tested: the local copy does not keep it; run on the BigQuery export to include it")
    # Each segment's current days are tested against its own days in the comparison window, with one query per
    # window. A day with data but no row for a segment counts as 0 clicks for that segment.
    segments_now = ctx["run"]("daily_segments", start, end)
    segments_before = ctx["run"]("daily_segments", comparison_start, comparison_end)
    findings.sources += [segments_now["folder"], segments_before["folder"]]
    segments = sorted({row["segment"] for row in segments_now["rows"] + segments_before["rows"]})

    def clicks_by_day(rows, segment):
        days = sorted({row["day"] for row in rows})
        segment_clicks = {row["day"]: row["clicks"] or 0 for row in rows if row["segment"] == segment}
        return days, [segment_clicks.get(day, 0) for day in days]

    tests = []
    for segment in segments:
        days_in_now, values_now = clicks_by_day(segments_now["rows"], segment)
        days_in_before, values_before = clicks_by_day(segments_before["rows"], segment)
        if len(days_in_now) >= 3 and len(days_in_before) >= 3:
            tests.append((segment, S.stratified_rank_test(values_now, values_before, days_in_now, days_in_before, n=4000)["p"]))
    adjusted_p = dict(zip([segment for segment, _p in tests], S.holm([p for _segment, p in tests])))
    ranked = sorted(contribution["rows"], key=lambda row: abs(row["clicks_change_per_day"]), reverse=True)
    findings.add("Level 3 - where? Segments, largest change first, with p adjusted for testing several (Holm): " + "; ".join(
        f"{row['segment']} {row['clicks_change_per_day']:+g}/day ({row['share_of_total_change_pct']}% of the change, adj. p="
        f"{adjusted_p.get(row['segment'], float('nan')):.3f})" for row in ranked) + ".", "contribution + daily_segments")
    top_segment = next((row for row in ranked if adjusted_p.get(row["segment"], 1) < alpha), None)
    if top_segment:
        drill = ctx["run"]("segment_drill", start, end, compare, segment=top_segment["segment"])
        findings.sources.append(drill["folder"])
        pages = [row for row in drill["rows"] if row["level"] == "page"][:5]
        queries = [row for row in drill["rows"] if row["level"] == "query"][:5]
        findings.add(f"Level 3 - inside {top_segment['segment']}: pages " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in pages)
                     + "; queries " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in queries) + ". " + (drill["notes"][0] if drill["notes"] else ""), "segment_drill")
        if outlier_days:
            days_left_out = sorted({row["day"] for row in outlier_days})
            drill_without = ctx["run"]("segment_drill", start, end, compare, exclude=days_left_out, segment=top_segment["segment"])
            findings.sources.append(drill_without["folder"])
            pages = [row for row in drill_without["rows"] if row["level"] == "page"][:5]
            queries = [row for row in drill_without["rows"] if row["level"] == "query"][:5]
            findings.add(f"Level 3 - inside {top_segment['segment']} without the outlier days ({', '.join(days_left_out)}): pages "
                         + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in pages)
                         + "; queries " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in queries) + ".", "segment_drill without outlier days")
    else:
        findings.add("Level 3 - no single segment's change is beyond normal variation after adjustment: the change is spread.", "decision")
    # With yoy the two periods are a year apart, so a step is looked for inside the current period only.
    series_days, series_clicks = (days_now, clicks_now) if compare == "yoy" else (days_prev + days_now, clicks_prev + clicks_now)
    step = S.change_point(series_clicks, series_days)
    if compare == "yoy" and not step:
        findings.add("Level 4 - when? With --compare yoy a step is looked for inside the current period only, which is too short "
                     "(14 days needed). Run with the previous period to date it.", "decision")
    if step:
        step_day = dt.date.fromisoformat(step["day"])
        near = events_between(ctx["cfg"], step_day - dt.timedelta(days=3), step_day + dt.timedelta(days=3))
        findings.add(f"Level 4 - when? The strongest step is on {step['day']} ({step['before']:.1f} -> {step['after']:.1f} clicks/day, medians, p={step['p']:.3f}). "
                     + (f"Events within 3 days: {'; '.join(near)}." if near else "No recorded event within 3 days: add releases, tests and migrations with `event add`."),
                     "change_point")
        if step["p"] < alpha and any(event.startswith("google") for event in near):
            findings.add("Level 4 - an update coincides: run the update_impact playbook for the movers inside the window and their control.", "decision")
    if compare == "previous":
        try:
            last_year = ctx["run"]("overview", (dt.date.fromisoformat(start) - dt.timedelta(days=364)).isoformat(), (dt.date.fromisoformat(end) - dt.timedelta(days=364)).isoformat(), "previous")
            findings.sources.append(last_year["folder"])
            last_year_site = next((row for row in last_year["rows"] if row.get("source_table") == "searchdata_site_impression"), None)
            if last_year_site:
                findings.add(f"Level 5 - seasonal? The same two periods last year changed by {last_year_site['clicks_change_pct']}% (this year {clicks_interval['pct']:+.1f}%). "
                             "Three complete years are needed to call it seasonal (run yoy_health).", "overview (last year)")
        except SystemExit as error:
            findings.add(f"Level 5 - no comparison with last year: {error}", "overview (last year)")
    findings.limit(f"tests compare days, weekday-matched; p-values are at the {alpha} level and stated; segment p-values are Holm-adjusted")
    findings.limit("a change point or an overlapping event is timing, not cause")
    _known_breaks(findings, ctx["cfg"], start, end, comparison_start, comparison_end, compare)
    return findings
