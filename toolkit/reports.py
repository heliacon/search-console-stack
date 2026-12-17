"""Named reports. Each builds one SQL query from the config and the parameters (aggregation only) and derives the
rest in Python, so the arithmetic is the same on SQLite and BigQuery. Rules (from the analysis skill):
per-day averages over the days that have data; named excluded days; year over year 364 days back (same weekdays);
impression-weighted position; one search type, stated on every result; anonymised queries kept in totals."""
import datetime as dt
import re
import statistics

D = dt.date.fromisoformat


def periods(start, end, compare, cfg):
    """-> (current, previous) as (start, end) date pairs. compare: 'previous' (same length, just before) or 'yoy'."""
    s, e = D(start), D(end)
    if e < s: raise ValueError("end is before start")
    n = (e - s).days + 1
    if compare == "yoy":
        k = cfg.get("periods", {}).get("yoy_alignment_days", 364)
        if n > k:
            raise ValueError(f"a year-over-year period can be at most {k} days; this one is {n} (the periods would overlap)")
        k = dt.timedelta(days=k)
        return (s, e), (s - k, e - k)
    if compare == "previous":
        return (s, e), (s - dt.timedelta(days=n), s - dt.timedelta(days=1))
    raise ValueError(f"compare must be 'previous' or 'yoy', not {compare!r}")


def calendar_days(p, excluded):
    n = (p[1] - p[0]).days + 1
    return n - sum(1 for x in excluded if p[0] <= D(x) <= p[1])


def _common(cfg, d, a, b, excluded, search_type):
    """WHERE clause shared by every report: property, both periods, ONE search type, excluded days."""
    w = [f"site_url = {d.string(cfg['site_url'])}",
         f"((data_date BETWEEN {d.date(a[0].isoformat())} AND {d.date(a[1].isoformat())})"
         f" OR (data_date BETWEEN {d.date(b[0].isoformat())} AND {d.date(b[1].isoformat())}))",
         f"search_type = {d.string(search_type)}"]
    if excluded:
        w.append("data_date NOT IN (" + ", ".join(d.date(x) for x in excluded) + ")")
    return " AND ".join(w)


def _period_col(d, a):
    return f"CASE WHEN data_date BETWEEN {d.date(a[0].isoformat())} AND {d.date(a[1].isoformat())} THEN 'now' ELSE 'prev' END"


def days_sql(cfg, d, a, b, excluded, st):
    """Days that have data in each period, counted in EACH table: the per-day divisor for reports on that table. The
    export lags 2-3 days, a comparison period can start before the data does, and the two tables can hold different
    days (the API pull writes no Discover or Google News rows to the site table; an interrupted pull leaves gaps)."""
    return "\n UNION ALL \n".join(
        f"SELECT '{t}' AS source_table, {_period_col(d, a)} AS period, COUNT(DISTINCT data_date) AS days "
        f"FROM {d.table(t)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 2"
        for t in ("searchdata_site_impression", "searchdata_url_impression"))


SITE, URL = "searchdata_site_impression", "searchdata_url_impression"


def day_notes(ndays, a, b, excluded, table):
    """ndays: {table: {period: days}}. Notes for the table the report reads."""
    notes, nd = [], ndays.get(table, {})
    for name, p in (("now", a), ("prev", b)):
        cal = calendar_days(p, excluded)
        if nd.get(name, 0) < cal:
            notes.append(f"{table}: {'current' if name == 'now' else 'comparison'} period {p[0]}..{p[1]} has data on "
                         f"{nd.get(name, 0)} of {cal} days; per-day values use the days with data")
    return notes


def segment_case(cfg, d):
    seg = cfg["segments"]; host = cfg.get("host", "")
    whens = [f"WHEN {d.regex('url', seg['patterns'][name].replace('{host}', host.replace('.', chr(92) + '.')))} THEN {d.string(name)}"
             for name in seg["order"]]
    return "CASE " + " ".join(whens) + f" ELSE {d.string(seg.get('other', 'other'))} END"


def insensitive(pattern):
    """Add the i flag once: merged into a leading flag group such as (?s), else prefixed as (?i)."""
    m = re.match(r"\(\?([a-zA-Z]+)\)", pattern)
    if m:
        return pattern if "i" in m.group(1) else f"(?{m.group(1)}i)" + pattern[m.end():]
    return "(?i)" + pattern


def class_case(cfg, d):
    brand = cfg.get("query_classes", {}).get("brand_regex", "")
    parts = [f"WHEN is_anonymized_query = {d.true} THEN 'anonymised'"]
    if brand:   # case-insensitive by a flag, so the pattern itself is never altered
        parts.append(f"WHEN {d.regex('query', insensitive(brand))} THEN 'brand'")
    return "CASE " + " ".join(parts) + " ELSE 'non-brand' END"


# ---------- derivations shared by the change reports ----------

def change_rows(raw, key, ndays):
    """raw: rows with key, period ('now'/'prev'), clicks, impressions, position_sum. Per-day values (over the days
    with data), change, share of the total change, and the click change split into an impressions part and a
    click-rate part. The two parts are rounded so that they add up to the rounded change exactly."""
    na, nb = ndays.get("now", 0), ndays.get("prev", 0)
    if not na or not nb:
        raise ValueError(f"a period has no days with data (current {na}, comparison {nb}); check the dates and exclusions")
    agg = {}
    for r in raw:
        g = agg.setdefault(r[key], {"now": [0, 0, 0.0], "prev": [0, 0, 0.0]})
        g[r["period"]] = [r["clicks"] or 0, r["impressions"] or 0, r["position_sum"] or 0.0]
    tot_change = sum(g["now"][0] / na - g["prev"][0] / nb for g in agg.values())
    out = []
    for k, g in agg.items():
        c1, i1, p1 = g["now"]; c0, i0, p0 = g["prev"]
        cpd1, cpd0, ipd1, ipd0 = c1 / na, c0 / nb, i1 / na, i0 / nb
        ctr1 = c1 / i1 if i1 else 0.0; ctr0 = c0 / i0 if i0 else 0.0
        change = round(cpd1 - cpd0, 2); from_imp = round((ipd1 - ipd0) * ctr0, 2)
        out.append({key: k, "clicks_per_day_now": round(cpd1, 2), "clicks_per_day_prev": round(cpd0, 2),
                    "clicks_change_per_day": change + 0.0,
                    "clicks_change_pct": round(100 * (cpd1 - cpd0) / cpd0, 1) + 0.0 if cpd0 else None,
                    "share_of_total_change_pct": round(100 * (cpd1 - cpd0) / tot_change, 1) + 0.0 if tot_change else None,
                    "from_impressions": from_imp + 0.0, "from_click_rate": round(change - from_imp, 2) + 0.0,
                    "impressions_per_day_now": round(ipd1, 1), "impressions_per_day_prev": round(ipd0, 1),
                    "ctr_now": round(ctr1, 4), "ctr_prev": round(ctr0, 4),
                    "position_now": round(p1 / i1 + 1, 2) if i1 else None, "position_prev": round(p0 / i0 + 1, 2) if i0 else None})
    return sorted(out, key=lambda r: r["clicks_change_per_day"])


# ---------- reports ----------

TABLES = (("searchdata_site_impression", "sum_top_position"), ("searchdata_url_impression", "sum_position"))


def overview(cfg, d, a, b, excluded, st):
    """Headline totals per day for both periods, from BOTH tables (the cross-check)."""
    where = _common(cfg, d, a, b, excluded, st)
    parts = [f"SELECT '{t}' AS source_table, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
             f"SUM(impressions) AS impressions, SUM({pos}) AS position_sum FROM {d.table(t)} WHERE {where} GROUP BY 2"
             for t, pos in TABLES]
    return "\n UNION ALL \n".join(parts)


def derive_overview(raw, cfg, a, b, excluded, ndays):
    rows, notes = [], []
    for t, _ in TABLES:
        notes += day_notes(ndays, a, b, excluded, t)
        part = [x for x in raw if x["source_table"] == t]
        if not part:
            notes.append(f"{t} has no rows for these periods"); continue
        rows += change_rows(part, "source_table", ndays.get(t, {}))
    by = {r["source_table"]: r for r in rows}
    s = by.get("searchdata_site_impression", {}).get("clicks_per_day_now")
    u = by.get("searchdata_url_impression", {}).get("clicks_per_day_now")
    tol = cfg.get("checks", {}).get("clicks_site_vs_url_tolerance_pct", 1.0)
    if s and u is not None:
        gap = round(100 * (u - s) / s, 2)
        notes.insert(0, f"cross-check: url-table clicks differ from site-table clicks by {gap}% (tolerance {tol}%)"
                        + (" - ok" if abs(gap) <= tol else " - CHECK"))
    else:
        notes.insert(0, "cross-check: not possible (a table has no clicks in the current period) - CHECK")
    return rows, notes


def contribution(cfg, d, a, b, excluded, st):
    """Change by segment (URL table)."""
    return (f"SELECT {segment_case(cfg, d)} AS segment, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions, SUM(sum_position) AS position_sum "
            f"FROM {d.table('searchdata_url_impression')} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")


def query_classes(cfg, d, a, b, excluded, st):
    """Change by query class: brand, non-brand, anonymised (site table)."""
    return (f"SELECT {class_case(cfg, d)} AS query_class, {_period_col(d, a)} AS period, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions, SUM(sum_top_position) AS position_sum "
            f"FROM {d.table('searchdata_site_impression')} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")


def reach(cfg, d, a, b, excluded, st):
    """Distinct pages and real queries with impressions, by segment and period (URL table). Can scan a lot: dry-run first."""
    return (f"SELECT {segment_case(cfg, d)} AS segment, {_period_col(d, a)} AS period, "
            f"COUNT(DISTINCT url) AS pages, "
            f"COUNT(DISTINCT CASE WHEN is_anonymized_query = {d.true} THEN NULL ELSE NULLIF(query, '') END) AS queries "
            f"FROM {d.table('searchdata_url_impression')} WHERE {_common(cfg, d, a, b, excluded, st)} AND impressions > 0 GROUP BY 1, 2")


def derive_reach(raw, cfg, a, b, excluded, ndays):
    agg = {}
    for r in raw:
        agg.setdefault(r["segment"], {})[r["period"]] = r
    out = []
    for k, g in sorted(agg.items()):
        n, p = g.get("now", {}), g.get("prev", {})
        out.append({"segment": k, "pages_now": n.get("pages", 0), "pages_prev": p.get("pages", 0),
                    "pages_change_pct": round(100 * (n.get("pages", 0) - p["pages"]) / p["pages"], 1) if p.get("pages") else None,
                    "queries_now": n.get("queries", 0), "queries_prev": p.get("queries", 0),
                    "queries_change_pct": round(100 * (n.get("queries", 0) - p["queries"]) / p["queries"], 1) if p.get("queries") else None})
    nd = ndays.get(URL, {})
    notes = [f"distinct counts over {nd.get('now', 0)} days with data (current) and {nd.get('prev', 0)} (comparison); "
             "a period with fewer days shows fewer distinct pages and queries; query counts do not add up across segments"]
    return out, notes + day_notes(ndays, a, b, excluded, URL)


def daily(cfg, d, a, b, excluded, st):
    """Daily totals for the current period (site table), for outlier days."""
    return (f"SELECT {d.day_text()} AS day, SUM(clicks) AS clicks, SUM(impressions) AS impressions, "
            f"SUM(sum_top_position) AS position_sum FROM {d.table('searchdata_site_impression')} "
            f"WHERE {_common(cfg, d, a, a, excluded, st)} GROUP BY 1 ORDER BY 1")


def events_on(cfg, day):
    out = []
    for e in cfg.get("events", {}).get("google", []):
        if D(e["start"]) <= day <= (D(e["end"]) if e.get("end") else dt.date.max):
            out.append(f"google {e['type']}")
    for e in cfg.get("site_events", []):
        if str(e.get("date", "")).startswith("<"): continue
        if D(e["date"]) == day: out.append("site: " + e.get("what", ""))
    return "; ".join(out)


def derive_outliers(raw, cfg, a, b, excluded, ndays, k=4.0):
    """Robust outliers: days whose clicks are more than k scaled MADs from the median of the period."""
    clicks = [r["clicks"] or 0 for r in raw]
    if len(clicks) < 7:
        return [], ["fewer than 7 days with data: no outlier test"]
    med = statistics.median(clicks); mad = statistics.median(abs(c - med) for c in clicks) * 1.4826
    if mad == 0:   # most days identical: the MAD is 0 and would hide any spike; use the mean absolute deviation
        mad = statistics.fmean(abs(c - med) for c in clicks) * 1.2533
    out = []
    for r in raw:
        z = (r["clicks"] - med) / mad if mad else 0.0
        out.append({"day": str(r["day"])[:10], "clicks": r["clicks"], "impressions": r["impressions"], "robust_z": round(z, 2),
                    "outlier": abs(z) > k, "events": events_on(cfg, D(str(r["day"])[:10]))})
    n = sum(r["outlier"] for r in out)
    return out, [f"median clicks/day {med:g}; {n} outlier day(s) at |robust z| > {k} (scaled MAD); exclude a day only when named and justified"]


def weekly(cfg, d, a, b, excluded, st):
    """Weekly totals for the current period (site table), weeks start Monday, with the days that have data."""
    return (f"SELECT {d.day_text(d.week())} AS week_start, COUNT(DISTINCT data_date) AS days, SUM(clicks) AS clicks, "
            f"SUM(impressions) AS impressions, SUM(sum_top_position) AS position_sum "
            f"FROM {d.table('searchdata_site_impression')} WHERE {_common(cfg, d, a, a, excluded, st)} GROUP BY 1 ORDER BY 1")


def derive_weekly(raw, cfg, a, b, excluded, ndays):
    out = []
    for r in raw:
        w = D(str(r["week_start"])[:10])
        ev = sorted({e for i in range(7) for e in events_on(cfg, w + dt.timedelta(days=i)).split("; ") if e})
        out.append({"week_start": w.isoformat(), "days": r["days"], "clicks": r["clicks"],
                    "clicks_per_day": round(r["clicks"] / r["days"], 2) if r["days"] else None, "impressions": r["impressions"],
                    "ctr": round(r["clicks"] / r["impressions"], 4) if r["impressions"] else None,
                    "position": round(r["position_sum"] / r["impressions"] + 1, 2) if r["impressions"] else None,
                    "events": "; ".join(ev)})
    breaks = [f"known break {k['date']}: {k['what']}" for k in cfg.get("known_breaks", [])]
    return out, ["compare weeks by clicks_per_day: a week at either end of the range, or with an excluded or missing day, has fewer than 7 days"] + breaks


REPORTS = {
    # name: (sql builder, derive function, what it answers)
    "overview": (overview, derive_overview, "headline clicks, impressions, CTR, position per day vs the comparison period, both tables"),
    "contribution": (contribution, lambda raw, cfg, a, b, x, nd: (change_rows(raw, "segment", nd.get(URL, {})), day_notes(nd, a, b, x, URL)), "which page segments drove the change"),
    "query_classes": (query_classes, lambda raw, cfg, a, b, x, nd: (change_rows(raw, "query_class", nd.get(SITE, {})), day_notes(nd, a, b, x, SITE)), "brand vs non-brand vs anonymised change"),
    "reach": (reach, derive_reach, "distinct pages and queries with impressions, by segment"),
    "outlier_days": (daily, derive_outliers, "days far from the period's median, with Google updates on those days"),
    "weekly": (weekly, derive_weekly, "weekly trend with Google update and site event labels"),
}
