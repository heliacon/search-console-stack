"""Analysis playbooks: a question maps to a fixed sequence of reports and fixed logic, so the same question gets the
same analysis and the same structured findings every time. Each finding carries its numbers and the report it came
from; limits are listed next to the findings. The logic only describes and ranks (largest first): it applies no
invented thresholds, and it never claims a cause from timing.

  python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28 [--compare previous|yoy]
  python3 -m toolkit.run ask update_impact  --start 2026-10-01 --end 2026-12-14
  python3 -m toolkit.run ask yoy_health     --start 2026-09-01 --end 2026-11-30
  python3 -m toolkit.run ask visibility     --start 2026-11-01 --end 2026-11-28
"""
import datetime as dt

from .reports import calendar_days

PLAYBOOKS = {
    "traffic_change": "Why did clicks go up or down? Headline, brand vs non-brand, page segments, impressions vs click "
                      "rate, reach, outlier days (with a sensitivity check), Google updates in the window, last year's same change.",
    "update_impact": "Did a Google update coincide with a change? Weekly trend with update markers, each update window "
                     "against the days before it (segments and top pages), outlier days. Timing only, never cause.",
    "yoy_health": "How are we doing against last year? Weekday-aligned year over year, the monthly series, brand split, "
                  "segments, and seasonality across years (needs three years to say anything).",
    "visibility": "Are we showing for fewer pages and searches? Reach by segment against the previous period and last year, "
                  "with impressions by segment.",
}
QUESTIONS = {   # how an agent should route a user's question; the first match is the playbook to run
    "traffic_change": ["why did traffic/clicks drop", "what drove the change", "why are we down", "what happened last month"],
    "update_impact": ["did the core update hit us", "was it a Google update", "what changed during the update"],
    "yoy_health": ["how are we doing vs last year", "year over year", "is it seasonal"],
    "visibility": ["are we showing for fewer pages", "is our footprint shrinking", "are we losing rankings breadth"],
}


def _pct(a, b):
    return round(100 * (a - b) / b, 1) if b else None


def _f(x):
    return None if x in (None, "") else float(x)


class Findings:
    def __init__(self, title):
        self.title, self.items, self.limits, self.sources = title, [], [], []

    def add(self, text, source):
        self.items.append((text, source))

    def limit(self, text):
        if text not in self.limits: self.limits.append(text)

    def markdown(self):
        out = [f"# {self.title}", ""]
        out += [f"{i}. {t}  \n   _source: {s}_" for i, (t, s) in enumerate(self.items, 1)]
        out += ["", "## Limits", ""] + [f"- {x}" for x in self.limits] + ["", "## Runs", ""] + [f"- {x}" for x in self.sources]
        return "\n".join(out) + "\n"


def run_playbook(name, ctx):
    """ctx: run(report, start, end, compare="previous", exclude=(), **opts) -> result dict (rows, notes, folder);
    start, end, compare, search_type, cfg. Returns Findings."""
    return {"traffic_change": traffic_change, "update_impact": update_impact, "yoy_health": yoy_health,
            "visibility": visibility}[name](ctx)


def _headline(fd, res, src):
    site = next((r for r in res["rows"] if r.get("source_table") == "searchdata_site_impression"), None)
    if not site: fd.add("no site-table data in this window", src); return None
    fd.add(f"Clicks per day {site['clicks_per_day_prev']} -> {site['clicks_per_day_now']} "
           f"({site['clicks_change_pct']}%); impressions per day {site['impressions_per_day_prev']} -> "
           f"{site['impressions_per_day_now']}; CTR {site['ctr_prev']} -> {site['ctr_now']}; average position "
           f"{site['position_prev']} -> {site['position_now']} (lower is higher on the page).", src)
    for n in res["notes"]:
        if n.startswith("cross-check"): fd.add(n, src)
    return site


def _ranked(fd, res, key, what, src):
    rows = sorted(res["rows"], key=lambda r: abs(_f(r["clicks_change_per_day"]) or 0), reverse=True)
    parts = [f"{r[key]} {r['clicks_change_per_day']:+g}/day ({r['share_of_total_change_pct']}% of the change)" for r in rows]
    if parts: fd.add(f"By {what}, largest first: " + "; ".join(parts) + ".", src)
    return rows


def traffic_change(ctx):
    s, e, cmp_ = ctx["start"], ctx["end"], ctx["compare"]
    fd = Findings(f"Why clicks changed: {s}..{e} against the {'same weekdays last year' if cmp_ == 'yoy' else 'previous period'} "
                  f"(search type {ctx['search_type']})")
    ov = ctx["run"]("overview", s, e, cmp_); fd.sources.append(ov["folder"])
    site = _headline(fd, ov, "overview")
    if site is None: return fd
    qc = ctx["run"]("query_classes", s, e, cmp_); fd.sources.append(qc["folder"])
    _ranked(fd, qc, "query_class", "query class", "query_classes")
    if not ctx["cfg"].get("query_classes", {}).get("brand_regex"):
        fd.limit("no brand pattern in the config: brand queries are counted as non-brand")
    co = ctx["run"]("contribution", s, e, cmp_); fd.sources.append(co["folder"])
    rows = _ranked(fd, co, "segment", "page segment", "contribution")
    imp = sum(_f(r["from_impressions"]) or 0 for r in rows); ctr = sum(_f(r["from_click_rate"]) or 0 for r in rows)
    tot = imp + ctr
    if tot:
        fd.add(f"Of the click change ({tot:+.2f}/day), {imp:+.2f} comes from impressions and {ctr:+.2f} from click rate "
               f"({round(100 * imp / tot)}% / {round(100 * ctr / tot)}%).", "contribution")
    re_ = ctx["run"]("reach", s, e, cmp_); fd.sources.append(re_["folder"])
    pn = sum(int(r["pages_now"]) for r in re_["rows"]); pp = sum(int(r["pages_prev"]) for r in re_["rows"])
    fd.add(f"Distinct pages with impressions: {pp} -> {pn} ({_pct(pn, pp)}%). Per segment: " +
           "; ".join(f"{r['segment']} pages {r['pages_change_pct']}%, queries {r['queries_change_pct']}%" for r in re_["rows"]) + ".", "reach")
    fd.limit("reach compares distinct counts; a period with fewer days of data shows fewer distinct pages and queries")
    out_days = []
    for label, (a0, a1) in (("current", (s, e)), ("comparison", tuple(ov["windows"][0]["comparison"]))):
        od = ctx["run"]("outlier_days", a0, a1); fd.sources.append(od["folder"])
        days = [r for r in od["rows"] if str(r["outlier"]) in ("True", "true", "1")]
        out_days += [r["day"] for r in days]
        if days:
            fd.add(f"Outlier days in the {label} period: " + "; ".join(f"{r['day']} ({r['clicks']} clicks, robust z {r['robust_z']}"
                   + (f", {r['events']}" if r["events"] else "") + ")" for r in days) + ".", "outlier_days")
    if out_days:
        sens = ctx["run"]("overview", s, e, cmp_, exclude=out_days); fd.sources.append(sens["folder"])
        s2 = next((r for r in sens["rows"] if r.get("source_table") == "searchdata_site_impression"), None)
        if s2:
            fd.add(f"Sensitivity: without those outlier days the change is {s2['clicks_change_pct']}% (with them "
                   f"{site['clicks_change_pct']}%). Exclude them in the final figures only if the cause is named.", "overview --exclude")
    else:
        fd.add("No outlier days in either period.", "outlier_days")
    ev = [x for x in ctx["cfg"].get("events", {}).get("google", [])
          if x["start"] <= e and (x.get("end") or "9999") >= ov["windows"][0]["comparison"][0]]
    if ev:
        fd.add("Google updates overlapping the two periods: " + "; ".join(f"{x['type']} {x['start']}..{x.get('end') or 'ongoing'}" for x in ev)
               + ". Run the update_impact playbook to see what moved inside each window.", "config events")
        fd.limit("Google update dates come from the config (SEO news sites unless verified); overlap is timing, not cause")
    if cmp_ == "previous":
        a0 = (dt.date.fromisoformat(ov["windows"][0]["comparison"][0]) - dt.timedelta(days=364)).isoformat()
        a1 = (dt.date.fromisoformat(e) - dt.timedelta(days=364)).isoformat()
        try:
            ly = ctx["run"]("overview", (dt.date.fromisoformat(s) - dt.timedelta(days=364)).isoformat(), a1, "previous")
            fd.sources.append(ly["folder"])
            l1 = next((r for r in ly["rows"] if r.get("source_table") == "searchdata_site_impression"), None)
            if l1:
                fd.add(f"The same two periods last year changed by {l1['clicks_change_pct']}% (this year "
                       f"{site['clicks_change_pct']}%). One earlier year cannot settle seasonality; run yoy_health with 3 years.", "overview (last year)")
        except SystemExit as x:
            fd.add(f"No comparison with last year: {x}", "overview (last year)")
    fd.limit(f"all figures are search type {ctx['search_type']}, per day over the days with data")
    for n in ov["notes"]:
        if not n.startswith("cross-check"): fd.limit(n)
    for k in ctx["cfg"].get("known_breaks", []):
        if k["date"] <= e: fd.limit(f"known break {k['date']}: {k['what']}")
    return fd


def update_impact(ctx):
    s, e = ctx["start"], ctx["end"]
    fd = Findings(f"Google updates and traffic: {s}..{e} (search type {ctx['search_type']})")
    wk = ctx["run"]("weekly", s, e); fd.sources.append(wk["folder"])
    marked = [r for r in wk["rows"] if r.get("events")]
    fd.add(f"{len(wk['rows'])} weeks; {len(marked)} with a Google update or site event. Clicks per day by week: " +
           "; ".join(f"{r['week_start']} {r['clicks_per_day']}" + (" [" + r["events"] + "]" if r.get("events") else "") for r in wk["rows"]) + ".", "weekly")
    try:
        uw = ctx["run"]("update_windows", s, e); fd.sources.append(uw["folder"])
        for w in uw["windows"]:
            if w.get("error"):
                fd.add(f"{w['label']}: not measured ({w['error']}).", "update_windows"); continue
            seg = [r for r in uw["rows"] if r.get("window") == w["label"] and r.get("level") == "segment"]
            tot = sum(_f(r["clicks_change_per_day"]) or 0 for r in seg)
            top = [r for r in uw["rows"] if r.get("window") == w["label"] and r.get("level") == "page"][:5]
            fd.add(f"{w['label']}: clicks per day {tot:+.2f} against the {w['comparison'][0]}..{w['comparison'][1]} days before; "
                   "segments: " + "; ".join(f"{r['key']} {r['clicks_change_per_day']:+g}" for r in seg) +
                   "; top pages: " + "; ".join(f"{r['key']} {r['clicks_change_per_day']:+g}" for r in top) + ".", "update_windows")
        for n in uw["notes"]:
            if "explain" in n: fd.add(n, "update_windows")
            elif "not measured" not in n: fd.limit(n)
    except SystemExit as x:
        fd.add(f"No update window: {x}", "update_windows")
    od = ctx["run"]("outlier_days", s, e); fd.sources.append(od["folder"])
    days = [r for r in od["rows"] if str(r["outlier"]) in ("True", "true", "1")]
    fd.add("Outlier days: " + ("; ".join(f"{r['day']} ({r['clicks']} clicks{', ' + r['events'] if r['events'] else ''})" for r in days) or "none") + ".", "outlier_days")
    fd.limit("timing only: a change inside a rollout window does not show the update caused it; check which queries "
             "and pages moved, and whether the same pages moved outside the window")
    fd.limit("Google update dates come from the config (SEO news sites unless verified against the Search Status Dashboard)")
    return fd


def yoy_health(ctx):
    s, e = ctx["start"], ctx["end"]
    fd = Findings(f"Year over year: {s}..{e} against the same weekdays a year earlier (search type {ctx['search_type']})")
    ov = ctx["run"]("overview", s, e, "yoy"); fd.sources.append(ov["folder"]); _headline(fd, ov, "overview --compare yoy")
    mo = ctx["run"]("yoy_monthly", s, e); fd.sources.append(mo["folder"])
    fd.add("By month: " + ("; ".join(f"{r['window']} {r['clicks_change_pct']}%" for r in mo["rows"]) or "none measured") + ".", "yoy_monthly")
    for w in mo["windows"]:
        if w.get("error"): fd.add(f"{w['label']}: not compared ({w['error']}).", "yoy_monthly")
    for n in mo["notes"]:
        if "not measured" not in n: fd.limit(n)
    qc = ctx["run"]("query_classes", s, e, "yoy"); fd.sources.append(qc["folder"]); _ranked(fd, qc, "query_class", "query class", "query_classes --compare yoy")
    co = ctx["run"]("contribution", s, e, "yoy"); fd.sources.append(co["folder"]); _ranked(fd, co, "segment", "page segment", "contribution --compare yoy")
    try:
        se = ctx["run"]("seasonality", s, e, years=3); fd.sources.append(se["folder"])
        full = []
        for w in se["windows"]:   # only years whose window has data on every day count towards the three
            a0, a1 = (dt.date.fromisoformat(x) for x in w["current"])
            need = calendar_days((a0, a1), ctx.get("exclude", []))   # named excluded days are not missing data
            if w["days_with_data"].get("searchdata_site_impression", {}).get("now", 0) >= need:
                full.append(w["label"])
            else:
                fd.limit(f"seasonality: {w['label']} ({w['current'][0]}..{w['current'][1]}) has missing days and is not counted")
        last = {y: [r for r in se["rows"] if r["window"] == y][-1] for y in full}
        if full:
            fd.add("Seasonality (each year indexed to its first full week = 100, last week shown): " +
                   "; ".join(f"{y} {last[y]['index_to_first_full_week']}" for y in full) + ".", "seasonality")
        if len(full) < 3:
            fd.add(f"Only {len(full)} year(s) with complete data in this window: seasonality cannot be settled (needs three).", "seasonality")
    except SystemExit as x:
        fd.add(f"No seasonality view: {x}", "seasonality")
    fd.limit("year over year uses the same dates 364 days back, so weekdays match")
    for k in ctx["cfg"].get("known_breaks", []):
        fd.limit(f"known break {k['date']}: {k['what']}")
    return fd


def visibility(ctx):
    s, e = ctx["start"], ctx["end"]
    fd = Findings(f"Visibility (distinct pages and queries with impressions): {s}..{e} (search type {ctx['search_type']})")
    for cmp_ in ("previous", "yoy"):
        try:
            re_ = ctx["run"]("reach", s, e, cmp_); fd.sources.append(re_["folder"])
        except SystemExit as x:
            fd.add(f"No {cmp_} comparison: {x}", "reach"); continue
        pn = sum(int(r["pages_now"]) for r in re_["rows"]); pp = sum(int(r["pages_prev"]) for r in re_["rows"])
        fd.add(f"Against the {'previous period' if cmp_ == 'previous' else 'same weekdays last year'}: pages with impressions "
               f"{pp} -> {pn} ({_pct(pn, pp)}%); by segment: " +
               "; ".join(f"{r['segment']} pages {r['pages_change_pct']}%, queries {r['queries_change_pct']}%" for r in re_["rows"]) + ".", f"reach --compare {cmp_}")
    co = ctx["run"]("contribution", s, e, "previous"); fd.sources.append(co["folder"])
    fd.add("Impressions per day by segment (previous -> current): " +
           "; ".join(f"{r['segment']} {r['impressions_per_day_prev']} -> {r['impressions_per_day_now']}" for r in co["rows"]) + ".", "contribution")
    fd.limit("flat impressions can hide a shrinking footprint, and a growing footprint can hide falling clicks")
    fd.limit("query counts are distinct within each segment and do not add up across segments")
    return fd
