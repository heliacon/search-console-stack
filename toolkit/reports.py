"""Named reports. Each one builds a single SQL query from the config and the parameters. The query only aggregates.
Python derives the rest, so the arithmetic is the same on SQLite and BigQuery. The rules come from the analysis skill:
per-day averages over the days that have data. Excluded days are named. Year over year looks 364 days back so the
weekdays match. Position is weighted by impressions. Each result has one search type and states it. Anonymised queries
stay in the totals."""
import datetime as dt
import re
import statistics

D = dt.date.fromisoformat


def periods(start, end, compare, cfg):
    """Returns (current, previous) as two (start, end) date pairs. compare is 'previous' for the same number of days
    just before, or 'yoy'."""
    start_date, end_date = D(start), D(end)
    if end_date < start_date:
        raise ValueError("end is before start")
    length_days = (end_date - start_date).days + 1
    if compare == "yoy":
        alignment = cfg.get("periods", {}).get("yoy_alignment_days", 364)
        if length_days > alignment:
            raise ValueError(f"a year-over-year period can be at most {alignment} days; this one is {length_days} (the periods would overlap)")
        alignment = dt.timedelta(days=alignment)
        return (start_date, end_date), (start_date - alignment, end_date - alignment)
    if compare == "previous":
        return (start_date, end_date), (start_date - dt.timedelta(days=length_days), start_date - dt.timedelta(days=1))
    raise ValueError(f"compare must be 'previous' or 'yoy', not {compare!r}")


def calendar_days(p, excluded):
    length_days = (p[1] - p[0]).days + 1
    return length_days - sum(1 for day in excluded if p[0] <= D(day) <= p[1])


def _common(cfg, dialect, current, comparison, excluded, search_type):
    """The WHERE clause every report shares: the property, both periods, one search type and the excluded days."""
    conditions = [f"site_url = {dialect.string(cfg['site_url'])}",
                  f"((data_date BETWEEN {dialect.date(current[0].isoformat())} AND {dialect.date(current[1].isoformat())})"
                  f" OR (data_date BETWEEN {dialect.date(comparison[0].isoformat())} AND {dialect.date(comparison[1].isoformat())}))",
                  f"search_type = {dialect.string(search_type)}"]
    if excluded:
        conditions.append("data_date NOT IN (" + ", ".join(dialect.date(day) for day in excluded) + ")")
    return " AND ".join(conditions)


def _period_col(dialect, current):
    return f"CASE WHEN data_date BETWEEN {dialect.date(current[0].isoformat())} AND {dialect.date(current[1].isoformat())} THEN 'now' ELSE 'prev' END"


def days_sql(cfg, d, a, b, excluded, st):
    """The days that have data in each period, counted in each table separately. This is the per-day divisor for the
    reports on that table. The export lags 2-3 days and a comparison period can start before the data does. The two
    tables can also hold different days: the API pull writes no Discover or Google News rows to the site table and an
    interrupted pull leaves gaps."""
    return "\n UNION ALL \n".join(
        f"SELECT '{table}' AS source_table, {_period_col(d, a)} AS period, COUNT(DISTINCT data_date) AS days "
        f"FROM {d.table(table)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 2"
        for table in ("searchdata_site_impression", "searchdata_url_impression"))


SITE, URL = "searchdata_site_impression", "searchdata_url_impression"


def day_notes(ndays, a, b, excluded, table):
    """ndays is {table: {period: days}}. Returns the notes for the table the report reads."""
    notes, days_in_table = [], ndays.get(table, {})
    for name, period in (("now", a), ("prev", b)):
        calendar_count = calendar_days(period, excluded)
        if days_in_table.get(name, 0) < calendar_count:
            notes.append(f"{table}: {'current' if name == 'now' else 'comparison'} period {period[0]}..{period[1]} has data on "
                         f"{days_in_table.get(name, 0)} of {calendar_count} days; per-day values use the days with data")
    return notes


def segment_case(cfg, d):
    segments = cfg["segments"]
    host = cfg.get("host", "")
    whens = [f"WHEN {d.regex('url', segments['patterns'][name].replace('{host}', host.replace('.', chr(92) + '.')))} THEN {d.string(name)}"
             for name in segments["order"]]
    return "CASE " + " ".join(whens) + f" ELSE {d.string(segments.get('other', 'other'))} END"


def insensitive(pattern):
    """Adds the i flag once. It joins a leading flag group such as (?s), or goes in front as (?i)."""
    flag_group = re.match(r"\(\?([a-zA-Z]+)\)", pattern)
    if flag_group:
        return pattern if "i" in flag_group.group(1) else f"(?{flag_group.group(1)}i)" + pattern[flag_group.end():]
    return "(?i)" + pattern


def class_case(cfg, d):
    brand = cfg.get("query_classes", {}).get("brand_regex", "")
    parts = [f"WHEN is_anonymized_query = {d.true} THEN 'anonymised'"]
    if brand:
        # A flag makes the match ignore case, so the pattern itself is never altered.
        parts.append(f"WHEN {d.regex('query', insensitive(brand))} THEN 'brand'")
    return "CASE " + " ".join(parts) + " ELSE 'non-brand' END"


def change_rows(raw, key, ndays):
    """raw holds rows with key, period ('now' or 'prev'), clicks, impressions and position_sum. Returns per-day values
    over the days with data, the change, the share of the total change and the click change split into an impressions
    part and a click-rate part. The two parts are rounded so they add up to the rounded change exactly."""
    days_now, days_prev = ndays.get("now", 0), ndays.get("prev", 0)
    if not days_now or not days_prev:
        raise ValueError(f"a period has no days with data (current {days_now}, comparison {days_prev}); check the dates and exclusions")
    totals = {}
    for row in raw:
        key_totals = totals.setdefault(row[key], {"now": [0, 0, 0.0], "prev": [0, 0, 0.0]})
        key_totals[row["period"]] = [row["clicks"] or 0, row["impressions"] or 0, row["position_sum"] or 0.0]
    total_change = sum(key_totals["now"][0] / days_now - key_totals["prev"][0] / days_prev for key_totals in totals.values())
    out = []
    for key_value, key_totals in totals.items():
        clicks_now, impressions_now, position_sum_now = key_totals["now"]
        clicks_prev, impressions_prev, position_sum_prev = key_totals["prev"]
        clicks_per_day_now, clicks_per_day_prev, impressions_per_day_now, impressions_per_day_prev = (
            clicks_now / days_now, clicks_prev / days_prev, impressions_now / days_now, impressions_prev / days_prev)
        ctr_now = clicks_now / impressions_now if impressions_now else 0.0
        ctr_prev = clicks_prev / impressions_prev if impressions_prev else 0.0
        # A key that is new in this period had no click rate before, so its whole change comes from impressions.
        rate_prev = ctr_prev if impressions_prev else ctr_now
        change = round(clicks_per_day_now - clicks_per_day_prev, 2)
        from_impressions = round((impressions_per_day_now - impressions_per_day_prev) * rate_prev, 2)
        out.append({key: key_value, "clicks_per_day_now": round(clicks_per_day_now, 2), "clicks_per_day_prev": round(clicks_per_day_prev, 2),
                    "clicks_change_per_day": change + 0.0,
                    "clicks_change_pct": round(100 * (clicks_per_day_now - clicks_per_day_prev) / clicks_per_day_prev, 1) + 0.0 if clicks_per_day_prev else None,
                    "share_of_total_change_pct": round(100 * (clicks_per_day_now - clicks_per_day_prev) / total_change, 1) + 0.0 if total_change else None,
                    "from_impressions": from_impressions + 0.0, "from_click_rate": round(change - from_impressions, 2) + 0.0,
                    "impressions_per_day_now": round(impressions_per_day_now, 1), "impressions_per_day_prev": round(impressions_per_day_prev, 1),
                    "ctr_now": round(ctr_now, 4), "ctr_prev": round(ctr_prev, 4),
                    "position_now": round(position_sum_now / impressions_now + 1, 2) if impressions_now else None,
                    "position_prev": round(position_sum_prev / impressions_prev + 1, 2) if impressions_prev else None})
    return sorted(out, key=lambda row: row["clicks_change_per_day"])


TABLES = (("searchdata_site_impression", "sum_top_position"), ("searchdata_url_impression", "sum_position"))


def overview(cfg, d, a, b, excluded, st):
    """Headline totals per day for both periods from both tables, so the two can be checked against each other."""
    where = _common(cfg, d, a, b, excluded, st)
    parts = [f"SELECT '{table}' AS source_table, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
             f"SUM(impressions) AS impressions, SUM({position_column}) AS position_sum FROM {d.table(table)} WHERE {where} GROUP BY 2"
             for table, position_column in TABLES]
    return "\n UNION ALL \n".join(parts)


def derive_overview(raw, cfg, a, b, excluded, ndays):
    rows, notes = [], []
    for table, _ in TABLES:
        notes += day_notes(ndays, a, b, excluded, table)
        table_rows = [row for row in raw if row["source_table"] == table]
        if not table_rows:
            notes.append(f"{table} has no rows for these periods")
            continue
        rows += change_rows(table_rows, "source_table", ndays.get(table, {}))
    by_table = {row["source_table"]: row for row in rows}
    site_clicks = by_table.get("searchdata_site_impression", {}).get("clicks_per_day_now")
    url_clicks = by_table.get("searchdata_url_impression", {}).get("clicks_per_day_now")
    tolerance = cfg.get("checks", {}).get("clicks_site_vs_url_tolerance_pct", 1.0)
    if site_clicks and url_clicks is not None:
        gap = round(100 * (url_clicks - site_clicks) / site_clicks, 2)
        notes.insert(0, f"cross-check: url-table clicks differ from site-table clicks by {gap}% (tolerance {tolerance}%)"
                        + (" - ok" if abs(gap) <= tolerance else " - CHECK"))
    else:
        notes.insert(0, "cross-check: not possible (a table has no clicks in the current period) - CHECK")
    return rows, notes


def contribution(cfg, d, a, b, excluded, st):
    """Change by segment, from the URL table."""
    return (f"SELECT {segment_case(cfg, d)} AS segment, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions, SUM(sum_position) AS position_sum "
            f"FROM {d.table('searchdata_url_impression')} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")


def query_classes(cfg, d, a, b, excluded, st):
    """Change by query class, from the site table: brand, non-brand and anonymised."""
    return (f"SELECT {class_case(cfg, d)} AS query_class, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions, SUM(sum_top_position) AS position_sum "
            f"FROM {d.table('searchdata_site_impression')} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")


def reach(cfg, d, a, b, excluded, st):
    """Distinct pages and real queries with impressions by segment and period, from the URL table. It can scan a lot
    of data, so dry-run it first."""
    return (f"SELECT {segment_case(cfg, d)} AS segment, {_period_col(d, a)} AS period, "
            f"{d.count_distinct('url', cfg.get('approx_distinct', False))} AS pages, "
            f"{d.count_distinct(f'CASE WHEN is_anonymized_query = {d.true} THEN NULL ELSE NULLIF(query, {chr(39)}{chr(39)}) END', cfg.get('approx_distinct', False))} AS queries "
            f"FROM {d.table('searchdata_url_impression')} WHERE {_common(cfg, d, a, b, excluded, st)} AND impressions > 0 GROUP BY 1, 2")


def derive_reach(raw, cfg, a, b, excluded, ndays):
    by_segment = {}
    for row in raw:
        by_segment.setdefault(row["segment"], {})[row["period"]] = row
    out = []
    for segment, by_period in sorted(by_segment.items()):
        now, prev = by_period.get("now", {}), by_period.get("prev", {})
        out.append({"segment": segment, "pages_now": now.get("pages", 0), "pages_prev": prev.get("pages", 0),
                    "pages_change_pct": round(100 * (now.get("pages", 0) - prev["pages"]) / prev["pages"], 1) if prev.get("pages") else None,
                    "queries_now": now.get("queries", 0), "queries_prev": prev.get("queries", 0),
                    "queries_change_pct": round(100 * (now.get("queries", 0) - prev["queries"]) / prev["queries"], 1) if prev.get("queries") else None})
    url_days = ndays.get(URL, {})
    notes = [f"distinct counts over {url_days.get('now', 0)} days with data (current) and {url_days.get('prev', 0)} (comparison)"
             + ("; approximate on BigQuery (about 1% error)" if cfg.get("engine") == "bigquery" and cfg.get("approx_distinct", False) else "") + "; "
             "a period with fewer days shows fewer distinct pages and queries; query counts do not add up across segments"]
    return out, notes + day_notes(ndays, a, b, excluded, URL)


def daily(cfg, d, a, b, excluded, st):
    """Daily totals for the current period from the site table, used to find outlier days."""
    return (f"SELECT {d.day_text()} AS day, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_top_position) AS position_sum FROM {d.table('searchdata_site_impression')} "
            f"WHERE {_common(cfg, d, a, a, excluded, st)} GROUP BY 1 ORDER BY 1")


def events_on(cfg, day):
    labels = []
    for event in cfg.get("events", {}).get("google", []):
        if D(event["start"]) <= day <= (D(event["end"]) if event.get("end") else dt.date.max):
            labels.append(f"google {event['type']}")
    for event in cfg.get("site_events", []):
        if str(event.get("date", "")).startswith("<"):
            continue
        if D(event["date"]) == day:
            labels.append("site: " + event.get("what", ""))
    return "; ".join(labels)


def derive_outliers(raw, cfg, a, b, excluded, ndays, k=4.0):
    """Robust outliers: days whose clicks are more than k scaled MADs from the median of the period."""
    clicks = [row["clicks"] or 0 for row in raw]
    if len(clicks) < 7:
        return [], ["fewer than 7 days with data: no outlier test"]
    median = statistics.median(clicks)
    scale = statistics.median(abs(count - median) for count in clicks) * 1.4826
    if scale == 0:
        # When most days are identical the MAD is 0 and would hide any spike, so the mean absolute deviation is used.
        scale = statistics.fmean(abs(count - median) for count in clicks) * 1.2533
    out = []
    for row in raw:
        robust_z = (row["clicks"] - median) / scale if scale else 0.0
        out.append({"day": str(row["day"])[:10], "clicks": row["clicks"], "impressions": row["impressions"], "robust_z": round(robust_z, 2),
                    "outlier": abs(robust_z) > k, "events": events_on(cfg, D(str(row["day"])[:10]))})
    outlier_count = sum(row["outlier"] for row in out)
    return out, [f"median clicks/day {median:g}; {outlier_count} outlier day(s) at |robust z| > {k} (scaled MAD); exclude a day only when named and justified"]


def weekly(cfg, d, a, b, excluded, st):
    """Weekly totals for the current period from the site table, with the days that have data. Weeks start on Monday."""
    return (f"SELECT {d.day_text(d.week())} AS week_start, COUNT(DISTINCT data_date) AS days, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions, SUM(sum_top_position) AS position_sum "
            f"FROM {d.table('searchdata_site_impression')} WHERE {_common(cfg, d, a, a, excluded, st)} GROUP BY 1 ORDER BY 1")


def derive_weekly(raw, cfg, a, b, excluded, ndays):
    out = []
    for row in raw:
        week_start = D(str(row["week_start"])[:10])
        events = sorted({event for offset in range(7)
                         for event in events_on(cfg, week_start + dt.timedelta(days=offset)).split("; ") if event})
        out.append({"week_start": week_start.isoformat(), "days": row["days"], "clicks": row["clicks"],
                    "clicks_per_day": round(row["clicks"] / row["days"], 2) if row["days"] else None, "impressions": row["impressions"],
                    "ctr": round(row["clicks"] / row["impressions"], 4) if row["impressions"] else None,
                    "position": round(row["position_sum"] / row["impressions"] + 1, 2) if row["impressions"] else None,
                    "events": "; ".join(events)})
    breaks = [f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}" for known_break in cfg.get("known_breaks", [])]
    return out, ["compare weeks by clicks_per_day: a week at either end of the range, or with an excluded or missing day, has fewer than 7 days"] + breaks


# A plan returns the windows a report covers. Each window runs as one query.

def plan_single(cfg, start, end, compare, opts):
    a, b = periods(start, end, compare, cfg)
    return [("", a, b)]


def plan_update_windows(cfg, start, end, compare, opts):
    """Each Google update that overlaps the range: the rollout window against the same number of days just before it."""
    range_start, range_end = D(start), D(end)
    out = []
    search_type = (opts.get("search_type") or "WEB").upper()
    # A Discover update affects Discover only.
    updates = [update for update in cfg.get("events", {}).get("google", [])
               if (update.get("type") == "discover") == (search_type == "DISCOVER")]
    span = lambda update: (D(update["start"]), D(update["end"]) if update.get("end") else dt.date.max)
    for update in updates:
        window_start, window_end = span(update)
        if window_start > range_end or window_end < range_start:
            continue
        # The window starts on the first day of the rollout even when that is before --start. It stops at --end.
        window_end = min(window_end, range_end)
        length_days = (window_end - window_start).days + 1
        before = (window_start - dt.timedelta(days=length_days), window_start - dt.timedelta(days=1))
        overlaps_before = [f"{other['type']} {other['start']}" for other in updates
                           if other is not update and span(other)[0] <= before[1] and span(other)[1] >= before[0]]
        overlaps_inside = [f"{other['type']} {other['start']}" for other in updates
                           if other is not update and span(other)[0] <= window_end and span(other)[1] >= window_start]
        label = f"{update['type']} update {update['start']}..{update.get('end') or 'ongoing'}"
        if overlaps_before:
            label += f" [the days before overlap {', '.join(overlaps_before)}]"
        if overlaps_inside:
            label += f" [overlaps {', '.join(overlaps_inside)}: the two cannot be separated]"
        out.append((label, (window_start, window_end), before))
    if not out:
        raise ValueError("no Google update in the config overlaps this range")
    return out


def plan_yoy_monthly(cfg, start, end, compare, opts):
    """Each calendar month in the range against the same dates 364 days back, so the weekdays match."""
    range_start, range_end = D(start), D(end)
    alignment = dt.timedelta(days=cfg.get("periods", {}).get("yoy_alignment_days", 364))
    out = []
    month_start = dt.date(range_start.year, range_start.month, 1)
    while month_start <= range_end:
        next_month = dt.date(month_start.year + (month_start.month == 12), month_start.month % 12 + 1, 1)
        current = (max(month_start, range_start), min(next_month - dt.timedelta(days=1), range_end))
        out.append((month_start.strftime("%Y-%m"), current, (current[0] - alignment, current[1] - alignment)))
        month_start = next_month
    return out


def plan_seasonality(cfg, start, end, compare, opts):
    """The same window in this year and earlier years, 364 days apart. Each one is indexed to its own first week."""
    range_start, range_end = D(start), D(end)
    years = int(opts.get("years") or cfg.get("periods", {}).get("seasonality_years", 3))
    alignment = cfg.get("periods", {}).get("yoy_alignment_days", 364)
    if (range_end - range_start).days + 1 > alignment:
        raise ValueError(f"a seasonality window can be at most {alignment} days")
    return [(f"year -{years_back}" if years_back else "this year",
             (range_start - dt.timedelta(days=alignment * years_back), range_end - dt.timedelta(days=alignment * years_back)),
             (range_start - dt.timedelta(days=alignment * years_back), range_end - dt.timedelta(days=alignment * years_back)))
            for years_back in range(years)]


def plan_outlier_drivers(cfg, start, end, compare, opts):
    """One day against the other days of the range. The period CASE puts the day in 'now' and the rest in 'prev'."""
    if not opts.get("day"):
        raise ValueError("outlier_drivers needs --day YYYY-MM-DD (see outlier_days)")
    day = D(opts["day"])
    if not D(start) <= day <= D(end):
        raise ValueError("--day must be inside --start..--end")
    return [(f"day {day}", (day, day), (D(start), D(end)))]


def site_totals(cfg, d, a, b, excluded, st):
    return (f"SELECT 'total' AS k, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_top_position) AS position_sum FROM {d.table(SITE)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 2")


def derive_totals(raw, cfg, a, b, excluded, ndays):
    rows = change_rows(raw, "k", ndays.get(SITE, {}))
    for row in rows:
        row.pop("k")
        row.pop("share_of_total_change_pct")
    return rows, day_notes(ndays, a, b, excluded, SITE)


def page_segments(cfg, d, a, b, excluded, st):
    """Pages with their segment for both periods, from the URL table. Python rolls them up to segments and page movers."""
    return (f"SELECT url, {segment_case(cfg, d)} AS segment, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions, SUM(sum_position) AS position_sum "
            f"FROM {d.table(URL)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2, 3")


def derive_update_window(raw, cfg, a, b, excluded, ndays, top=15):
    url_days = ndays.get(URL, {})
    by_segment = {}
    for row in raw:
        totals = by_segment.setdefault((row["segment"], row["period"]),
                                       {"segment": row["segment"], "period": row["period"], "clicks": 0, "impressions": 0, "position_sum": 0.0})
        for column in ("clicks", "impressions", "position_sum"):
            totals[column] += row[column] or 0
    rows = [dict(level="segment", key=row.pop("segment"), **row) for row in change_rows(list(by_segment.values()), "segment", url_days)]
    pages = change_rows([dict(row, key=row["url"]) for row in raw], "key", url_days)
    movers = sorted(pages, key=lambda row: abs(row["clicks_change_per_day"]), reverse=True)[:top]
    total_change = sum(row["clicks_change_per_day"] for row in pages)
    share = round(100 * sum(row["clicks_change_per_day"] for row in movers) / total_change, 1) if total_change else None
    rows += [dict(level="page", **row) for row in movers]
    return rows, day_notes(ndays, a, b, excluded, URL) + [
        (f"top {top} page movers explain {share}% of the change (a small share means the change is spread)" if share is not None
         else "no net change in clicks per day inside this window against the days before it: no share to give"),
        "timing only: a change inside a rollout window does not show the update caused it"]


def weekly_window(cfg, d, a, b, excluded, st):
    return (f"SELECT {d.day_text(d.week())} AS week_start, COUNT(DISTINCT data_date) AS days, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions FROM {d.table(SITE)} WHERE {_common(cfg, d, a, a, excluded, st)} GROUP BY 1 ORDER BY 1")


def derive_seasonality(raw, cfg, a, b, excluded, ndays):
    rows, first_full_week = [], None
    for index, row in enumerate(sorted(raw, key=lambda row: str(row["week_start"]))):
        clicks_per_day = row["clicks"] / row["days"] if row["days"] else None
        if first_full_week is None and row["days"] == 7:
            first_full_week = clicks_per_day
        rows.append({"week": index + 1, "week_start": str(row["week_start"])[:10], "days": row["days"],
                     "clicks_per_day": round(clicks_per_day, 2) if clicks_per_day is not None else None,
                     "index_to_first_full_week": round(100 * clicks_per_day / first_full_week, 1) if first_full_week and clicks_per_day is not None else None})
    days_with_data, calendar_count = ndays.get(SITE, {}).get("now", 0), calendar_days(a, excluded)
    notes = [] if raw else ["no data in this window"]
    if raw and days_with_data < calendar_count:
        notes.append(f"data on {days_with_data} of {calendar_count} days: this window is not complete and does not count towards the three years")
    return rows, notes


def outlier_drivers(cfg, d, a, b, excluded, st):
    """Pages from the URL table and real queries from the site table behind one day, against the other days of the range."""
    where = _common(cfg, d, a, b, excluded, st)
    return (f"SELECT 'page' AS level, url AS key, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_position) AS position_sum FROM {d.table(URL)} WHERE {where} GROUP BY 2, 3\n UNION ALL \n"
            f"SELECT 'query' AS level, query AS key, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_top_position) AS position_sum FROM {d.table(SITE)} WHERE {where} AND is_anonymized_query <> {d.true} GROUP BY 2, 3")


def derive_outlier_drivers(raw, cfg, a, b, excluded, ndays, top=15):
    rows = []
    for level, table in (("page", URL), ("query", SITE)):
        level_rows = change_rows([row for row in raw if row["level"] == level], "key", ndays.get(table, {}))
        rows += [dict(level=level, **row) for row in sorted(level_rows, key=lambda row: abs(row["clicks_change_per_day"]), reverse=True)[:top]]
    return rows, [f"'now' is the single day {a[0]}; 'prev' is the average of the other days of the range",
                  "the day's events: " + (events_on(cfg, a[0]) or "none in the config")]


BUCKETS = [(1, 1.5, "1"), (1.5, 2.5, "2"), (2.5, 3.5, "3"), (3.5, 5.5, "4-5"), (5.5, 10.5, "6-10"), (10.5, 20.5, "11-20"), (20.5, 1e9, "21+")]


def ctr_drivers(cfg, d, a, b, excluded, st):
    """Clicks, impressions and average position per query and period from the site table, then grouped into buckets by
    that position. Anonymised rows have no position per query, so they form a group of their own."""
    per_query = (f"SELECT CASE WHEN is_anonymized_query = {d.true} THEN '(anonymised)' ELSE query END AS q, {_period_col(d, a)} AS period, "
                 f"SUM(clicks) AS clicks, SUM(impressions) AS impressions, SUM(sum_top_position) AS position_sum "
                 f"FROM {d.table(SITE)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")
    bucket_case = " ".join(f"WHEN position_sum / NULLIF(impressions, 0) + 1 < {high} THEN '{label}'" for _low, high, label in BUCKETS)
    return (f"SELECT CASE WHEN q = '(anonymised)' THEN 'anonymised' {bucket_case} ELSE '21+' END AS bucket, period, "
            f"SUM(clicks) AS clicks, SUM(impressions) AS impressions FROM ({per_query}) t GROUP BY 1, 2")


def derive_ctr_drivers(raw, cfg, a, b, excluded, ndays):
    """Splits the site CTR change into three parts that add up to the change exactly.
    - Position mix: impressions moving between position buckets, valued at the average of the two periods' click
      rates. A ranking shift does this. So does a change in the query set, with new queries arriving low or high.
    - Click rate at the same position: click rates changing within each bucket. Titles, snippets, SERP features and
      intent do this.
    - Anonymised: the whole contribution of the anonymised group, which has no position per query.
    A bucket with impressions in only one period has no rate in the other. Its rate from the other period stands in,
    so all of its effect counts as mix. A query that moved buckets moved position, which is not a click-rate change."""
    buckets = {}
    for row in raw:
        buckets.setdefault(row["bucket"], {"now": (0, 0), "prev": (0, 0)})[row["period"]] = (row["clicks"] or 0, row["impressions"] or 0)
    impressions_now_total = sum(totals["now"][1] for totals in buckets.values())
    impressions_prev_total = sum(totals["prev"][1] for totals in buckets.values())
    clicks_now_total = sum(totals["now"][0] for totals in buckets.values())
    clicks_prev_total = sum(totals["prev"][0] for totals in buckets.values())
    if not impressions_now_total or not impressions_prev_total:
        raise ValueError("a period has no impressions")
    bucket_order = [label for _low, _high, label in BUCKETS] + ["anonymised"]
    rows, from_mix, from_rate, from_anonymised = [], 0.0, 0.0, 0.0
    for bucket in sorted(buckets, key=lambda bucket: bucket_order.index(bucket) if bucket in bucket_order else 99):
        (clicks_now, impressions_now), (clicks_prev, impressions_prev) = buckets[bucket]["now"], buckets[bucket]["prev"]
        share_now, share_prev = impressions_now / impressions_now_total, impressions_prev / impressions_prev_total
        rate_now = clicks_now / impressions_now if impressions_now else None
        rate_prev = clicks_prev / impressions_prev if impressions_prev else None
        if rate_now is None:
            rate_now = rate_prev
        if rate_prev is None:
            rate_prev = rate_now
        mix_part = (share_now - share_prev) * (rate_prev + rate_now) / 2
        rate_part = (rate_now - rate_prev) * (share_prev + share_now) / 2
        if bucket == "anonymised":
            from_anonymised += mix_part + rate_part
            mix_part = rate_part = 0.0
        from_mix += mix_part
        from_rate += rate_part
        rows.append({"bucket": bucket, "impressions_prev": impressions_prev, "impressions_now": impressions_now,
                     "impression_share_prev": round(share_prev, 4), "impression_share_now": round(share_now, 4),
                     "ctr_prev": round(clicks_prev / impressions_prev, 4) if impressions_prev else None,
                     "ctr_now": round(clicks_now / impressions_now, 4) if impressions_now else None,
                     "from_position_mix": round(mix_part, 5) + 0.0, "from_same_position_ctr": round(rate_part, 5) + 0.0,
                     "from_anonymised": round(from_anonymised if bucket == "anonymised" else 0.0, 5) + 0.0})
    ctr_change = clicks_now_total / impressions_now_total - clicks_prev_total / impressions_prev_total
    note = (f"CTR {clicks_prev_total / impressions_prev_total:.4f} -> {clicks_now_total / impressions_now_total:.4f} ({ctr_change:+.4f}): "
            f"{from_mix:+.4f} from position mix (impressions moving between "
            f"position buckets: rankings shifting, or the query set changing), {from_rate:+.4f} from click rate at the same position "
            f"(titles, snippets, SERP features, intent), {from_anonymised:+.4f} from the anonymised group")
    return rows, [note, "small buckets move a lot by chance: check impressions_prev and impressions_now before reading a bucket"]


def plan_update_drivers(cfg, start, end, compare, opts):
    """Each update window against the days before it, plus a control: those days against the days before them.
    A page or query that moved inside the window but not in the control is the evidence that update timing needs."""
    out = []
    for label, a, b in plan_update_windows(cfg, start, end, compare, opts):
        length_days = (b[1] - b[0]).days + 1
        out.append((label + " | inside", a, b))
        out.append((label + " | control", b, (b[0] - dt.timedelta(days=length_days), b[0] - dt.timedelta(days=1))))
    return out


def derive_update_drivers(raw, cfg, a, b, excluded, ndays, top=25):
    rows = []
    for level, table in (("page", URL), ("query", SITE)):
        level_rows = change_rows([row for row in raw if row["level"] == level], "key", ndays.get(table, {}))
        rows += [dict(level=level, **row) for row in sorted(level_rows, key=lambda row: abs(row["clicks_change_per_day"]), reverse=True)[:top]]
    return rows, ["anonymised queries are left out of the query list (they have no query text)"]


def page_lifecycle(cfg, d, a, b, excluded, st):
    return (f"SELECT url, {segment_case(cfg, d)} AS segment, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions FROM {d.table(URL)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2, 3")


def derive_page_lifecycle(raw, cfg, a, b, excluded, ndays):
    """Per segment: the pages that are new with impressions only now, lost with impressions only before, growing,
    shrinking or flat. Each group carries the change in clicks per day it accounts for."""
    url_days = ndays.get(URL, {})
    days_now, days_prev = url_days.get("now", 0), url_days.get("prev", 0)
    if not days_now or not days_prev:
        raise ValueError("a period has no days with data")
    pages = {}
    for row in raw:
        page = pages.setdefault(row["url"], {"segment": row["segment"], "now": (0, 0), "prev": (0, 0)})
        page[row["period"]] = (row["clicks"] or 0, row["impressions"] or 0)
    by_group = {}
    for page in pages.values():
        (clicks_now, impressions_now), (clicks_prev, impressions_prev) = page["now"], page["prev"]
        impressions_per_day_now, impressions_per_day_prev = impressions_now / days_now, impressions_prev / days_prev
        if not impressions_prev and not impressions_now:
            # A page with no impressions in either period is not part of this comparison.
            continue
        state = ("new" if not impressions_prev else "lost" if not impressions_now
                 else "growing" if impressions_per_day_now > impressions_per_day_prev
                 else "shrinking" if impressions_per_day_now < impressions_per_day_prev else "flat")
        group = by_group.setdefault((page["segment"], state), [0, 0.0])
        group[0] += 1
        group[1] += clicks_now / days_now - clicks_prev / days_prev
    rows = [{"segment": segment, "state": state, "pages": page_count, "clicks_change_per_day": round(change, 2) + 0.0}
            for (segment, state), (page_count, change) in sorted(by_group.items())]
    return rows, day_notes(ndays, a, b, excluded, URL) + ["state by impressions per day; clicks change is per day over the days with data"]


def brand_queries(cfg, d, a, b, excluded, st):
    return (f"SELECT query, SUM(impressions) AS impressions, SUM(clicks) AS clicks FROM {d.table(SITE)} "
            f"WHERE {_common(cfg, d, a, a, excluded, st)} AND is_anonymized_query <> {d.true} GROUP BY 1 "
            f"ORDER BY 2 DESC LIMIT 5000")


def derive_brand_helper(raw, cfg, a, b, excluded, ndays, cut=0.75):
    """The top queries and which of them the brand pattern matches. Unmatched queries with a word close to a brand word
    are listed for the user to review, since they are likely misspellings or variants. Nothing is added to the pattern
    automatically."""
    import difflib
    pattern = cfg.get("query_classes", {}).get("brand_regex", "")
    if not pattern:
        return [{"query": row["query"], "impressions": row["impressions"], "clicks": row["clicks"]} for row in raw[:50]], \
               ["no brand_regex in the config: these are the top queries; pick the brand names and variants from them"]
    brand_regex = re.compile(insensitive(pattern))
    matched = [row for row in raw if brand_regex.search(row["query"] or "")]
    brand_words = {word for row in matched for word in re.findall(r"[a-z0-9]+", row["query"].lower())
                   if len(word) >= 4 and brand_regex.search(word)}
    if not brand_words:
        return [{"query": row["query"], "impressions": row["impressions"], "clicks": row["clicks"], "matched": bool(brand_regex.search(row["query"] or ""))}
                for row in raw[:50]], ["no single brand word of 4 or more letters found in the pattern's matches (short, non-ASCII or "
                                       "multi-word brand): these are the top queries, with whether the pattern matches each"]
    rows = []
    for row in raw:
        query = (row["query"] or "").lower()
        if brand_regex.search(query):
            continue
        candidates = [(word, brand_word, difflib.SequenceMatcher(None, word, brand_word).ratio(), "similar")
                      for word in re.findall(r"[a-z0-9]+", query) if len(word) >= 4 for brand_word in brand_words]
        candidates = [candidate for candidate in candidates if candidate[2] >= cut]
        # A brand word joined to another word, such as acmeshoes.
        candidates += [(word, brand_word, 1.0, "contains") for word in re.findall(r"[a-z0-9]+", query)
                       for brand_word in brand_words if brand_word in word and word != brand_word]
        if candidates:
            word, brand_word, ratio, why = max(candidates, key=lambda candidate: candidate[2])
            rows.append({"query": row["query"], "impressions": row["impressions"], "clicks": row["clicks"], "word": word,
                         "close_to": brand_word, "why": why, "similarity": round(ratio, 2)})
    notes = [f"the pattern matches {len(matched)} of the top {len(raw)} queries; brand words found: {', '.join(sorted(brand_words)) or 'none'}",
             f"{len(rows)} unmatched queries have a word that contains a brand word or is at least {cut} similar to one: "
             "review them before changing brand_regex (similar words can be different words, for example acne / acme)"]
    return sorted(rows, key=lambda row: -row["impressions"]), notes


def query_group_case(cfg, d, name):
    # Keys that start with _ are notes such as "_note", not groups.
    groups = {group_name: grouping for group_name, grouping in cfg.get("query_groups", {}).items() if not group_name.startswith("_")}
    if not groups:
        raise ValueError("no query_groups in the config")
    grouping = groups[name] if name else next(iter(groups.values()))
    whens = [f"WHEN {d.regex('query', insensitive(grouping['patterns'][group]))} THEN {d.string(group)}" for group in grouping["order"]]
    return (f"CASE WHEN is_anonymized_query = {d.true} THEN 'anonymised' " + " ".join(whens)
            + f" ELSE {d.string(grouping.get('other', 'other'))} END")


def plan_query_groups(cfg, start, end, compare, opts):
    if opts.get("query_grouping") and opts["query_grouping"] not in cfg.get("query_groups", {}):
        raise ValueError(f"no query grouping {opts['query_grouping']!r} in the config")
    if not [group_name for group_name in cfg.get("query_groups", {}) if not group_name.startswith("_")]:
        raise ValueError("no query_groups in the config: add named regex groups of queries (topics)")
    a, b = periods(start, end, compare, cfg)
    return [("", a, b)]


def query_groups_sql(cfg, d, a, b, excluded, st):
    name = cfg.get("_query_grouping")
    return (f"SELECT {query_group_case(cfg, d, name)} AS query_group, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions, SUM(sum_top_position) AS position_sum "
            f"FROM {d.table(SITE)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")


def url_impressions(cfg, d, a, b, excluded, st):
    return (f"SELECT url, SUM(impressions) AS impressions, SUM(clicks) AS clicks FROM {d.table(URL)} "
            f"WHERE {_common(cfg, d, a, a, excluded, st)} GROUP BY 1")


def derive_segment_helper(raw, cfg, a, b, excluded, ndays, top=40):
    """The URL structure by impressions: the top path prefixes one and two levels deep, the share each one holds and
    the segment the current patterns put it in. A note gives how much falls into 'other'. Use it to write patterns from
    evidence."""
    import urllib.parse
    segments = cfg["segments"]
    host = cfg.get("host", "")
    patterns = [(name, re.compile(segments["patterns"][name].replace("{host}", re.escape(host)))) for name in segments["order"]]
    assign = lambda url: next((name for name, pattern in patterns if pattern.search(url)), segments.get("other", "other"))
    total_impressions = sum(row["impressions"] or 0 for row in raw) or 1
    by_prefix, other_impressions = {}, 0
    for row in raw:
        url = row["url"] or ""
        path_parts = urllib.parse.urlparse(url).path.strip("/").split("/")
        segment = assign(url)
        if segment == segments.get("other", "other"):
            other_impressions += row["impressions"] or 0
        for depth in (1, 2):
            if depth > 1 and len(path_parts) < depth:
                # A page one level deep has no second-level prefix.
                continue
            prefix = "/" + "/".join(path_parts[:depth]) if path_parts != [""] else "/"
            totals = by_prefix.setdefault((depth, prefix), {"pages": 0, "impressions": 0, "clicks": 0, "segments": {}})
            totals["pages"] += 1
            totals["impressions"] += row["impressions"] or 0
            totals["clicks"] += row["clicks"] or 0
            totals["segments"][segment] = totals["segments"].get(segment, 0) + 1
    rows = [{"depth": depth, "path_prefix": prefix, "pages": totals["pages"], "impressions": totals["impressions"],
             "impression_share": round(totals["impressions"] / total_impressions, 4), "clicks": totals["clicks"],
             "current_segments": "; ".join(f"{name} ({count})" for name, count in sorted(totals["segments"].items(), key=lambda item: -item[1]))}
            for (depth, prefix), totals in by_prefix.items()]
    rows = sorted(rows, key=lambda row: (row["depth"], -row["impressions"]))
    rows = [row for row in rows if row["depth"] == 1][:top] + [row for row in rows if row["depth"] == 2][:top]
    return rows, [f"{round(100 * other_impressions / total_impressions, 1)}% of impressions fall into '{segments.get('other', 'other')}' with the current patterns",
                  "a prefix split across several segments may need its own pattern; first match wins, in the config's order"]


def daily_segments(cfg, d, a, b, excluded, st):
    """Daily clicks and impressions per segment for one span, from the URL table. This is the input for alerts and
    event impact."""
    return (f"SELECT {d.day_text()} AS day, {segment_case(cfg, d)} AS segment, SUM(clicks) AS clicks, SUM(impressions) AS impressions "
            f"FROM {d.table(URL)} WHERE {_common(cfg, d, a, a, excluded, st)} GROUP BY 1, 2 ORDER BY 1")


def derive_daily_segments(raw, cfg, a, b, excluded, ndays):
    return [dict(row, day=str(row["day"])[:10]) for row in raw], []


def all_events(cfg):
    """Google updates and site events such as releases, tests and migrations as one timeline of (start, end, label)."""
    out = [(D(event["start"]), D(event["end"]) if event.get("end") else None, f"google {event['type']} update")
           for event in cfg.get("events", {}).get("google", [])]
    out += [(D(event["date"]), D(event["date"]), f"{event.get('kind', 'site')}: {event.get('what', '')}") for event in cfg.get("site_events", [])
            if not str(event.get("date", "")).startswith("<")]
    return sorted(out, key=lambda item: item[0])


def events_between(cfg, s, e):
    return [label + f" ({event_start}{'..' + str(event_end) if event_end and event_end != event_start else ''})"
            for event_start, event_end, label in all_events(cfg)
            if event_start <= e and (event_end or dt.date.max) >= s]


def daily_both(cfg, d, a, b, excluded, st):
    """Daily site totals for both periods from the site table. This is the input for the level-0 tests and the change
    point."""
    return (f"SELECT {d.day_text()} AS day, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_top_position) AS position_sum FROM {d.table(SITE)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2 ORDER BY 1")


def plan_segment_drill(cfg, start, end, compare, opts):
    segment = opts.get("segment")
    names = list(cfg["segments"]["order"]) + [cfg["segments"].get("other", "other")]
    if not segment or segment not in names:
        raise ValueError(f"segment_drill needs --segment, one of: {', '.join(names)}")
    a, b = periods(start, end, compare, cfg)
    return [(f"segment {segment}", a, b)]


def segment_drill(cfg, d, a, b, excluded, st):
    """Pages and real queries inside one segment for both periods, from the URL table. It shows where inside the
    segment the change sits."""
    where = _common(cfg, d, a, b, excluded, st) + f" AND {segment_case(cfg, d)} = {d.string(cfg['_segment'])}"
    return (f"SELECT 'page' AS level, url AS key, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_position) AS position_sum FROM {d.table(URL)} WHERE {where} GROUP BY 2, 3\n UNION ALL \n"
            f"SELECT 'query' AS level, query AS key, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_position) AS position_sum FROM {d.table(URL)} WHERE {where} AND is_anonymized_query <> {d.true} AND query <> '' GROUP BY 2, 3")


def derive_segment_drill(raw, cfg, a, b, excluded, ndays, top=20):
    rows = []
    for level in ("page", "query"):
        level_rows = change_rows([row for row in raw if row["level"] == level], "key", ndays.get(URL, {}))
        rows += [dict(level=level, **row) for row in sorted(level_rows, key=lambda row: abs(row["clicks_change_per_day"]), reverse=True)[:top]]
    total_change = sum(row["clicks_change_per_day"] for row in change_rows([row for row in raw if row["level"] == "page"], "key", ndays.get(URL, {})))
    top_pages = sum(row["clicks_change_per_day"] for row in rows if row["level"] == "page")
    share = round(100 * top_pages / total_change, 1) if total_change else None
    return rows, [f"the top {top} pages hold {share}% of this segment's change (small: spread across many pages; large: concentrated)"]



def movers(cfg, d, a, b, excluded, st):
    """Pages and real queries for both periods across the whole site, from the URL table."""
    where = _common(cfg, d, a, b, excluded, st)
    return (f"SELECT 'page' AS level, url AS key, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_position) AS position_sum FROM {d.table(URL)} WHERE {where} GROUP BY 2, 3\n UNION ALL \n"
            f"SELECT 'query' AS level, query AS key, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_position) AS position_sum FROM {d.table(URL)} WHERE {where} AND is_anonymized_query <> {d.true} AND query <> '' GROUP BY 2, 3")


def derive_movers(raw, cfg, a, b, excluded, ndays, top=25):
    """The pages and queries whose clicks per day rose most and fell most (top of each), largest change first."""
    rows = []
    for level in ("page", "query"):
        level_rows = change_rows([row for row in raw if row["level"] == level], "key", ndays.get(URL, {}))
        # Gains and losses each get their own top list, so a site that grows overall still shows its losses.
        gains = sorted((row for row in level_rows if row["clicks_change_per_day"] > 0), key=lambda row: -row["clicks_change_per_day"])[:top]
        losses = sorted((row for row in level_rows if row["clicks_change_per_day"] < 0), key=lambda row: row["clicks_change_per_day"])[:top]
        rows += [dict(level=level, **row) for row in sorted(gains + losses, key=lambda row: abs(row["clicks_change_per_day"]), reverse=True)]
        # The pages and queries with the most clicks now, for top lists.
        rows += [dict(level=f"top {level}", **row) for row in sorted(level_rows, key=lambda row: row["clicks_per_day_now"], reverse=True)[:top]]
    return rows, day_notes(ndays, a, b, excluded, URL)

def by_dimension(col):
    """Change by one dimension of the site table. device is DESKTOP, MOBILE or TABLET. country is an ISO 3166-1
    alpha-3 code."""
    def build(cfg, d, a, b, excluded, st):
        return (f"SELECT {col}, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
                f"SUM(sum_top_position) AS position_sum FROM {d.table(SITE)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")
    return build


def derive_by(col):
    def derive(raw, cfg, a, b, excluded, ndays):
        rows = change_rows(raw, col, ndays.get(SITE, {}))
        return (sorted(rows, key=lambda row: abs(row["clicks_change_per_day"]), reverse=True),
                ["largest change first; position is the site table's top position per query"] + day_notes(ndays, a, b, excluded, SITE))
    return derive


APPEARANCE_KEEP = ("data_date", "site_url", "url", "query", "is_anonymized_query", "is_anonymized_discover", "country",
                   "search_type", "device", "impressions", "clicks", "sum_position")


def appearance(cfg, d, a, b, excluded, st):
    """Clicks and impressions per search appearance. It runs on the BigQuery export only, because the local copy does
    not keep the is_* columns. The is_* columns are read from each row, not from a list. Google adds and retires
    appearance types, so a list written today would drift. `* EXCEPT` leaves url and query out of the row, so BigQuery
    does not scan them. One impression can carry several appearances. The rows overlap and do not add up: '(all)' is
    the true total."""
    if d.engine != "bigquery":
        raise SystemExit("appearance runs on the BigQuery export only: the local copy does not keep the is_* search-appearance columns")
    where = _common(cfg, d, a, b, excluded, st)
    flags = (f"TO_JSON_STRING((SELECT AS STRUCT t.* EXCEPT ({', '.join(APPEARANCE_KEEP)})))")
    return (f"SELECT flag AS appearance, period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, SUM(position_sum) AS position_sum FROM ("
            f"SELECT {_period_col(d, a)} AS period, clicks, impressions, sum_position AS position_sum, {flags} AS j "
            f"FROM {d.table(URL)} t WHERE {where}), UNNEST(REGEXP_EXTRACT_ALL(j, r'\"(is_[a-z0-9_]+)\":true')) AS flag GROUP BY 1, 2"
            f"\n UNION ALL \n"
            f"SELECT '(all)' AS appearance, {_period_col(d, a)} AS period, SUM(clicks), SUM(impressions), SUM(sum_position) "
            f"FROM {d.table(URL)} WHERE {where} GROUP BY 1, 2")


def derive_appearance(raw, cfg, a, b, excluded, ndays):
    rows = change_rows(raw, "appearance", ndays.get(URL, {}))
    all_row = next((row for row in rows if row["appearance"] == "(all)"), None)
    for row in rows:
        # Appearances overlap, so a share of the summed change means nothing.
        row.pop("share_of_total_change_pct", None)
        if all_row and row is not all_row:
            row["impression_share_now"] = round(row["impressions_per_day_now"] / all_row["impressions_per_day_now"], 4) if all_row["impressions_per_day_now"] else None
            row["impression_share_prev"] = round(row["impressions_per_day_prev"] / all_row["impressions_per_day_prev"], 4) if all_row["impressions_per_day_prev"] else None
    rows = sorted(rows, key=lambda row: (row["appearance"] != "(all)", -abs(row["clicks_change_per_day"])))
    return rows, ["one impression can carry several appearances: rows overlap and do not add up; '(all)' is the total",
                  "an appearance missing from one period has no row for it there (0 per day)"] + day_notes(ndays, a, b, excluded, URL)


class Report:
    def __init__(self, build, derive, what, plan=plan_single, table=SITE):
        self.build, self.derive, self.what, self.plan, self.table = build, derive, what, plan, table


REPORTS = {
    "overview": Report(overview, derive_overview, "headline clicks, impressions, CTR, position per day vs the comparison period, both tables"),
    "contribution": Report(contribution, lambda raw, cfg, a, b, excluded, ndays: (change_rows(raw, "segment", ndays.get(URL, {})), day_notes(ndays, a, b, excluded, URL)),
                           "which page segments drove the change (impressions vs click-rate split)", table=URL),
    "query_classes": Report(query_classes, lambda raw, cfg, a, b, excluded, ndays: (change_rows(raw, "query_class", ndays.get(SITE, {})), day_notes(ndays, a, b, excluded, SITE)),
                            "brand vs non-brand vs anonymised change"),
    "reach": Report(reach, derive_reach, "distinct pages and queries with impressions, by segment", table=URL),
    "outlier_days": Report(daily, derive_outliers, "days far from the period's median, with Google updates on those days"),
    "outlier_drivers": Report(outlier_drivers, derive_outlier_drivers, "pages and queries behind one day (--day), against the rest of the range", plan=plan_outlier_drivers),
    "weekly": Report(weekly, derive_weekly, "weekly trend with Google update and site event labels"),
    "update_windows": Report(page_segments, derive_update_window, "what moved inside each Google update window vs the days just before (segments and top pages)", plan=plan_update_windows, table=URL),
    "yoy_monthly": Report(site_totals, derive_totals, "each month against the same weekdays a year earlier", plan=plan_yoy_monthly),
    "seasonality": Report(weekly_window, derive_seasonality, "the same window this year and earlier years, each indexed to its first full week", plan=plan_seasonality),
    "ctr_drivers": Report(ctr_drivers, derive_ctr_drivers, "why click rate changed: position mix (ranking) vs click rate at the same position (presentation)"),
    "update_drivers": Report(outlier_drivers, derive_update_drivers, "pages and queries that moved inside each update window, with a control (did they move before it?)", plan=plan_update_drivers),
    "page_lifecycle": Report(page_lifecycle, derive_page_lifecycle, "new, lost, growing and shrinking pages per segment, with the clicks each group accounts for", table=URL),
    "brand_helper": Report(brand_queries, derive_brand_helper, "top queries the brand pattern misses that look like brand variants or misspellings, for review"),
    "query_groups": Report(query_groups_sql, lambda raw, cfg, a, b, excluded, ndays: (change_rows(raw, "query_group", ndays.get(SITE, {})), day_notes(ndays, a, b, excluded, SITE)),
                           "change by your own query groups (topics by regex, from the config's query_groups)", plan=plan_query_groups),
    "daily_both": Report(daily_both, lambda raw, cfg, a, b, excluded, ndays: ([dict(row, day=str(row["day"])[:10]) for row in raw], []),
                         "daily site totals for both periods (input for significance tests and the change point)"),
    "segment_drill": Report(segment_drill, derive_segment_drill, "pages and queries inside one segment (--segment): where inside it the change sits",
                            plan=plan_segment_drill, table=URL),
    "daily_segments": Report(daily_segments, derive_daily_segments, "daily clicks and impressions per segment (input for alerts and event_impact)", table=URL),
    "movers": Report(movers, derive_movers, "pages and queries whose clicks per day changed most, site-wide", table=URL),
    "devices": Report(by_dimension("device"), derive_by("device"), "change by device (desktop, mobile, tablet), largest first"),
    "countries": Report(by_dimension("country"), derive_by("country"), "change by country, largest first"),
    "appearance": Report(appearance, derive_appearance, "change by search appearance (rich-result type); BigQuery export only, rows overlap", table=URL),
    "segment_helper": Report(url_impressions, derive_segment_helper, "your URL structure by impressions and how the segment patterns cover it, to write patterns from evidence", table=URL),
}
