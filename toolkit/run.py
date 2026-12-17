"""Run named reports the same way every time (see AGENTS.md, "Analysis with the toolkit").

  python3 -m toolkit.run list                             the reports
  python3 -m toolkit.run playbooks                        the analysis playbooks and the questions they answer
  python3 -m toolkit.run ask <playbook> --start ... --end ... [--compare previous|yoy]   run a playbook: FINDINGS.md
  python3 -m toolkit.run run <report> --start YYYY-MM-DD --end YYYY-MM-DD [--compare previous|yoy]
        [--day YYYY-MM-DD] [--years N] [--exclude d1,d2] [--search-type WEB] [--engine sqlite|bigquery] [--json]
  python3 -m toolkit.run sql <report> ...                 print the SQL only
  python3 -m toolkit.run sqlfile queries/site/site_overview.sql [--set OLD=NEW ...]   a standard report, translated
  python3 -m toolkit.run check                            re-run the config's known_periods; totals must not change
  python3 -m toolkit.run record --start ... --end ...     add a period's totals to known_periods
  python3 -m toolkit.run refresh [--days 28]              the standard set for the latest days, with changes since last
  python3 -m toolkit.run render runs/<dir>                an HTML page from a run or refresh folder

SQLite runs in-process. BigQuery runs through the `bq` command line, signed in as the user, read-only: a dry run
first, a stop above cost_limit_gb, and --maximum_bytes_billed as a second guard. Every run writes a folder under
runs/ with result.csv, query.sql and manifest.json (parameters, windows, bytes, rows, query hash, notes)."""
import argparse, csv, datetime as dt, hashlib, io, json, os, re, sqlite3, subprocess, sys, time
from .dialect import Dialect
from .reports import REPORTS, days_sql, SITE, URL

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEXT_COLUMNS = {"key", "query", "url", "page", "segment", "query_class", "site_url", "period", "source_table", "level",
                "week_start", "day", "last_day", "year_month", "year", "week", "country", "device", "search_type", "name"}
STANDARD_SET = ["overview", "contribution", "query_classes", "reach", "outlier_days", "weekly"]


def load_config(path):
    if not os.path.exists(path):
        raise SystemExit(f"no config at {path}: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    cfg = json.load(open(path))
    for k in ("site_url", "segments"):
        if k not in cfg: raise SystemExit(f"config is missing {k!r}")
    if str(cfg["site_url"]).startswith("<"):
        raise SystemExit("config site_url is still a placeholder: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    uses_host = any("{host}" in p for p in cfg["segments"].get("patterns", {}).values())
    if uses_host and (not cfg.get("host") or str(cfg["host"]).startswith("<")):
        raise SystemExit("config host is missing or a placeholder, and the segment patterns use {host}")
    if cfg.get("engine") == "bigquery" and str(cfg.get("project", "<")).startswith("<"):
        raise SystemExit("config engine is bigquery but project is a placeholder")
    return cfg


def _check_date(x, what):
    ok = re.fullmatch(r"\d{4}-\d{2}-\d{2}", x or "")   # strict: newer Pythons' fromisoformat accepts 20261102
    try: ok = ok and dt.date.fromisoformat(x)
    except ValueError: ok = None
    if not ok: raise SystemExit(f"{what} {x!r} is not a YYYY-MM-DD date")


def windows(report, cfg, engine, start, end, compare, search_type, exclude, opts=None):
    """-> list of (label, report sql, days sql, current, comparison). Refuses ambiguous input up front."""
    if report not in REPORTS: raise SystemExit(f"unknown report {report!r}; see `list`")
    if search_type.upper() == "ALL":
        raise SystemExit("one search type per result (for example WEB); ALL would mix web, image, video, news and Discover")
    _check_date(start, "--start"); _check_date(end, "--end")
    for x in exclude: _check_date(x, "excluded day")
    rep, d, st = REPORTS[report], Dialect(engine, cfg.get("project"), cfg.get("dataset")), search_type.upper()
    try: plan = rep.plan(cfg, start, end, compare, opts or {})
    except ValueError as e: raise SystemExit(str(e))
    return [(label, rep.build(cfg, d, a, b, exclude, st), days_sql(cfg, d, a, b, exclude, st), a, b) for label, a, b in plan]


def build(report, cfg, engine, start, end, compare, search_type, exclude, opts=None):
    """Single-window form, kept for callers and tests: -> (sql, days sql, current, comparison)."""
    _label, sql, dsql, a, b = windows(report, cfg, engine, start, end, compare, search_type, exclude, opts)[0]
    return sql, dsql, a, b


def strip_comments(sql):
    return "\n".join(l for l in sql.splitlines() if not l.lstrip().startswith("--"))


# ---------- standard queries/*.sql reports, translated ----------

def translate(sql, cfg, engine, sets=()):
    """A standard report for this config and engine: property, table names, SQLite date functions -> BigQuery."""
    d = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    sql = strip_comments(sql)
    for pair in sets:
        old, new = pair.split("=", 1); sql = sql.replace(old, new)
    sql = sql.replace("'sc-domain:example.com'", d.string(cfg["site_url"]))
    sql = re.sub(r"`?[\w-]+\.[\w-]+\.(searchdata_(?:site|url)_impression)`?", lambda m: d.table(m.group(1)), sql)   # qualified
    sql = re.sub(r"(?<![.`\w])(searchdata_(?:site|url)_impression)\b(?!`)", lambda m: d.table(m.group(1)), sql)       # bare
    if engine == "bigquery":
        sql = re.sub(r"DATE\(\s*data_date\s*,\s*'-6 days'\s*,\s*'weekday 1'\s*\)", "DATE_TRUNC(data_date, WEEK(MONDAY))", sql)
        sql = re.sub(r"strftime\(\s*'([^']+)'\s*,\s*data_date\s*\)", r"FORMAT_DATE('\1', data_date)", sql)
        sql = re.sub(r"\bis_anonymized_query\s*=\s*0\b", "is_anonymized_query = FALSE", sql)
        sql = re.sub(r"\bis_anonymized_query\s*=\s*1\b", "is_anonymized_query = TRUE", sql)
        left = re.findall(r"strftime|'weekday \d'|julianday|date\(\s*'now'", sql, re.I)
        if left: raise SystemExit(f"SQLite date functions left after translation: {left}")
    return sql


# ---------- engines ----------

def run_sqlite(sql, cfg):
    db = sqlite3.connect(os.path.join(ROOT, cfg.get("sqlite_db", "GSC-setup/gsc.db")))
    db.create_function("REGEXP", 2, lambda pat, s: s is not None and re.search(pat, s) is not None, deterministic=True)
    db.row_factory = sqlite3.Row
    rows = [dict(r) for r in db.execute(sql)]
    db.close()
    return rows, None


def run_bigquery(sql, cfg):
    limit = int(float(cfg.get("cost_limit_gb", 20)) * 1e9)
    base = ["bq", "--quiet", f"--project_id={cfg['project']}", "query", "--use_legacy_sql=false"]
    dry = subprocess.run(base + ["--dry_run"], input=sql, capture_output=True, text=True)
    m = re.search(r"process (\d+) bytes", dry.stdout + dry.stderr)
    if dry.returncode != 0 or not m:
        raise SystemExit("dry run failed:\n" + (dry.stderr or dry.stdout)[-1500:])
    nbytes = int(m.group(1))
    if nbytes > limit:
        raise SystemExit(f"dry run: {nbytes / 1e9:.1f} GB is above cost_limit_gb ({limit / 1e9:g} GB). Narrow the dates or raise the limit.")
    res = subprocess.run(base + ["--format=csv", "--max_rows=1000000", f"--maximum_bytes_billed={limit}"],
                         input=sql, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit("query failed:\n" + res.stderr[-1500:])
    return coerce(list(csv.DictReader(io.StringIO(res.stdout)))), nbytes


def coerce(rows):
    """bq --format=csv returns text: numbers back to numbers, but never in text columns ("007") or for nan/inf."""
    for r in rows:
        for k, v in r.items():
            if k in TEXT_COLUMNS or not re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]?\d+)?", v or ""): continue
            r[k] = int(v) if re.fullmatch(r"-?\d+", v) else float(v)
    return rows


def engine_of(cfg, engine):
    return engine or cfg.get("engine", "sqlite")


def runner_for(engine):
    return run_bigquery if engine == "bigquery" else run_sqlite


# ---------- running a report ----------

def run_report(report, cfg, engine, start, end, compare="previous", search_type="WEB", exclude=(), opts=None):
    """-> dict(label, rows, notes, sql, windows, bytes). Multi-window reports get a 'window' column."""
    exclude = list(exclude); runner = runner_for(engine); rep = REPORTS[report]
    cfg = dict(cfg, engine=engine)   # notes (for example approximate counts) describe the engine that ran
    all_rows, notes, sqls, wins, nbytes = [], [], [], [], 0
    for label, sql, dsql, a, b in windows(report, cfg, engine, start, end, compare, search_type, exclude, opts):
        sql, dsql = strip_comments(sql), strip_comments(dsql)
        raw, b1 = runner(sql, cfg); draw, b2 = runner(dsql, cfg)
        nbytes = None if b1 is None else nbytes + b1 + (b2 or 0)
        ndays = {}
        for r in draw: ndays.setdefault(r["source_table"], {})[r["period"]] = int(r["days"])
        err = None
        try: rows, n = rep.derive(raw, cfg, a, b, exclude, ndays)
        except ValueError as e:
            if not label: raise SystemExit(str(e))
            rows, n, err = [], [f"not measured: {e}"], str(e)
        if label:
            rows = [dict(window=label, **r) for r in rows]; n = [f"{label}: {x}" for x in n]
        all_rows += rows; notes += n; sqls.append(sql)
        wins.append({"label": label, "current": [str(a[0]), str(a[1])], "comparison": [str(b[0]), str(b[1])],
                     "days_with_data": ndays, "error": err})
    w0 = wins[0]
    label = f"{report}; search type {search_type.upper()}; " + (
        f"current {w0['current'][0]}..{w0['current'][1]}; compared with {w0['comparison'][0]}..{w0['comparison'][1]} ({compare})"
        if len(wins) == 1 else f"{len(wins)} windows in {start}..{end}")
    if exclude: label += f"; excluded days {', '.join(exclude)}"
    return {"report": report, "label": label, "rows": all_rows, "notes": notes, "sql": "\n;\n".join(sqls),
            "windows": wins, "bytes_processed": nbytes}


def save(res, out_root, name, extra):
    base = os.path.join(out_root, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "_" + name)
    out, n = base, 1
    while os.path.exists(out):   # two runs of one report in the same second must not overwrite each other
        n += 1; out = f"{base}-{n}"
    os.makedirs(out)
    rows = res["rows"]
    with open(os.path.join(out, "result.csv"), "w", newline="") as f:
        if rows:
            cols = list(dict.fromkeys(k for r in rows for k in r))
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
    open(os.path.join(out, "query.sql"), "w").write(res["sql"] + "\n")
    man = {k: res[k] for k in ("report", "label", "notes", "windows", "bytes_processed") if k in res}
    man.update(extra); man["rows"] = len(rows); man["query_sha256"] = hashlib.sha256(res["sql"].encode()).hexdigest()
    json.dump(man, open(os.path.join(out, "manifest.json"), "w"), indent=2)
    return out


def show(res, out, as_json):
    if as_json:
        print(json.dumps({"label": res["label"], "notes": res["notes"], "rows": res["rows"], "saved": out}, default=str)); return
    print(res["label"])
    for n in res["notes"]: print("note:", n)
    rows = res["rows"]
    if rows:
        cols = list(dict.fromkeys(k for r in rows for k in r))
        print("\t".join(cols))
        for r in rows[:60]: print("\t".join("" if r.get(c) is None else str(r.get(c)) for c in cols))
        if len(rows) > 60: print(f"... {len(rows) - 60} more rows in result.csv")
    print(f"\nsaved: {os.path.relpath(out, ROOT)}")


# ---------- known periods and refresh ----------

def period_totals(cfg, engine, start, end, st):
    """Raw clicks and impressions (not per day) in both tables, for known-period checks."""
    d = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    sql = "\n UNION ALL \n".join(
        f"SELECT '{t}' AS source_table, SUM(clicks) AS clicks, SUM(impressions) AS impressions FROM {d.table(t)} "
        f"WHERE site_url = {d.string(cfg['site_url'])} AND search_type = {d.string(st)} "
        f"AND data_date BETWEEN {d.date(start)} AND {d.date(end)}" for t in (SITE, URL))
    rows, _ = runner_for(engine)(sql, cfg)
    return {r["source_table"]: {"clicks": r["clicks"] or 0, "impressions": r["impressions"] or 0} for r in rows}


def latest_day(cfg, engine, st):
    d = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    rows, _ = runner_for(engine)(f"SELECT {d.day_text('MAX(data_date)')} AS last_day FROM {d.table(SITE)} "
                                 f"WHERE site_url = {d.string(cfg['site_url'])} AND search_type = {d.string(st)}", cfg)
    if not rows or not rows[0]["last_day"]: raise SystemExit("no data for this property and search type")
    return str(rows[0]["last_day"])[:10]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="toolkit.run", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["list", "playbooks", "ask", "sql", "run", "sqlfile", "check", "record", "refresh", "render"])
    ap.add_argument("target", nargs="?", help="report name, .sql file, or run folder")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--engine"); ap.add_argument("--start"); ap.add_argument("--end")
    ap.add_argument("--compare", default="previous", choices=["previous", "yoy"])
    ap.add_argument("--search-type"); ap.add_argument("--day"); ap.add_argument("--years", type=int)
    ap.add_argument("--days", type=int, default=28, help="refresh: length of the latest period")
    ap.add_argument("--exclude", default="", help="comma-separated YYYY-MM-DD days to leave out (named and justified)")
    ap.add_argument("--set", action="append", default=[], help="sqlfile: replace text OLD=NEW (dates, url pattern)")
    ap.add_argument("--label", default="", help="record: a name for the known period")
    ap.add_argument("--json", action="store_true", help="print the result as JSON (for agents)")
    ap.add_argument("--out", default=os.path.join(ROOT, "runs"))
    a = ap.parse_args(argv)

    if a.action == "list":
        for k, r in REPORTS.items(): print(f"{k:16} {r.what}")
        return
    if a.action == "playbooks":
        from .playbooks import PLAYBOOKS, QUESTIONS
        for k, what in PLAYBOOKS.items():
            print(f"{k:15} {what}\n{'':15} questions: " + " | ".join(QUESTIONS[k]))
        return
    if a.action == "render":
        if not a.target: ap.error("render needs a run folder, for example runs/<time>_ask-traffic_change")
        from .render import render
        print(render(a.target)); return
    cfg = load_config(a.config)
    engine = engine_of(cfg, a.engine)
    st = (a.search_type or cfg.get("default_search_type", "WEB")).upper()
    excl = sorted(set(cfg.get("exclude_days", [])) | {x.strip() for x in a.exclude.split(",") if x.strip()})
    opts = {"day": a.day, "years": a.years}

    if a.action == "sqlfile":
        if not a.target or not os.path.exists(a.target): ap.error("sqlfile needs a path to a .sql report")
        sql = translate(open(a.target).read(), cfg, engine, a.set)
        rows, nbytes = runner_for(engine)(sql, cfg)
        res = {"report": os.path.basename(a.target), "label": f"{a.target}; engine {engine}; replacements {a.set or 'none'}",
               "rows": rows, "notes": ["dates and url patterns are the file's own unless replaced with --set"], "sql": sql,
               "bytes_processed": nbytes}
        show(res, save(res, a.out, "sqlfile_" + os.path.basename(a.target)[:-4], {"engine": engine}), a.json); return

    if a.action in ("check", "record"):
        if a.action == "record":
            if not (a.start and a.end): ap.error("record needs --start and --end")
            _check_date(a.start, "--start"); _check_date(a.end, "--end")
            if a.end < a.start: raise SystemExit("--end is before --start")
            tot = period_totals(cfg, engine, a.start, a.end, st)
            cfg.setdefault("known_periods", []).append({"label": a.label or f"{a.start}..{a.end}", "start": a.start, "end": a.end,
                                                       "search_type": st, "engine": engine, "totals": tot,
                                                       "recorded": dt.date.today().isoformat()})
            tmp = a.config + ".tmp"; json.dump(cfg, open(tmp, "w"), indent=2); os.replace(tmp, a.config)
            print(f"recorded {a.start}..{a.end} ({st}): {tot}"); return
        kps = cfg.get("known_periods", [])
        if not kps: raise SystemExit("no known_periods in the config: add one with `record`")
        bad = 0
        for k in kps:
            now = period_totals(cfg, engine, k["start"], k["end"], k["search_type"])
            ok = now == k["totals"]; bad += not ok
            same = k.get("engine", engine) == engine
            print(f"{'ok     ' if ok else 'CHANGED'} {k['label']} ({k['search_type']}): recorded {k['totals']} now {now}"
                  + ("" if same else f" [recorded on {k.get('engine')}, checked on {engine}: a difference may be the copy, not the data]"))
        if bad: raise SystemExit(f"{bad} known period(s) changed: find out why before reporting new numbers")
        return

    if a.action == "refresh":
        end = latest_day(cfg, engine, st)
        start = (dt.date.fromisoformat(end) - dt.timedelta(days=a.days - 1)).isoformat()
        tag = f"{st}-{a.days}d"
        prev = sorted(p for p in (os.listdir(a.out) if os.path.isdir(a.out) else [])
                      if re.fullmatch(rf"refresh-\d{{4}}-\d\d-\d\d-{re.escape(tag)}(-\d{{6}})?", p) and p < f"refresh-{end}-{tag}")
        root = os.path.join(a.out, f"refresh-{end}-{tag}")
        if os.path.exists(root): root += "-" + dt.datetime.now().strftime("%H%M%S")   # a second refresh on the same day
        os.makedirs(root)
        summary = [f"# Refresh {start}..{end} (search type {st}), compared with the previous {a.days} days", ""]
        for name in STANDARD_SET:
            res = run_report(name, cfg, engine, start, end, "previous", st, excl)
            out = save(res, root, name, {"engine": engine, "start": start, "end": end})
            summary.append(f"- {name}: {len(res['rows'])} rows ({os.path.basename(out)})" + "".join(f"\n  - note: {n}" for n in res["notes"]))
        if prev:
            summary += ["", f"## Changes since {prev[-1]} (same search type and length)", ""] + _diff_overview(os.path.join(a.out, prev[-1]), root)
        open(os.path.join(root, "SUMMARY.md"), "w").write("\n".join(summary) + "\n")
        print("\n".join(summary)); print(f"\nsaved: {os.path.relpath(root, ROOT)}"); return

    if a.action == "ask":
        from .playbooks import PLAYBOOKS, run_playbook
        if a.target not in PLAYBOOKS: ap.error(f"unknown playbook {a.target!r}; see `playbooks`")
        if not (a.start and a.end): ap.error("ask needs --start and --end")
        root = os.path.join(a.out, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + f"_ask-{a.target}")

        def run(report, start, end, compare="previous", exclude=(), **o):
            res = run_report(report, cfg, engine, start, end, compare, st, sorted(set(excl) | set(exclude)), dict(opts, **o))
            res["folder"] = os.path.relpath(save(res, root, report, {"engine": engine, "start": start, "end": end, "compare": compare}), ROOT)
            return res
        fd = run_playbook(a.target, {"run": run, "start": a.start, "end": a.end, "compare": a.compare, "search_type": st,
                                     "cfg": cfg, "exclude": excl})
        open(os.path.join(root, "FINDINGS.md"), "w").write(fd.markdown())
        json.dump({"playbook": a.target, "title": fd.title, "findings": [{"text": t, "source": s} for t, s in fd.items],
                   "limits": fd.limits, "runs": fd.sources}, open(os.path.join(root, "findings.json"), "w"), indent=2)
        print(json.dumps({"title": fd.title, "findings": fd.items, "limits": fd.limits, "saved": root}) if a.json else fd.markdown())
        if not a.json: print(f"saved: {os.path.relpath(root, ROOT)}")
        return

    if not (a.target and a.start and a.end): ap.error("report, --start and --end are required")
    if a.action == "sql":
        for label, sql, _d, _a, _b in windows(a.target, cfg, engine, a.start, a.end, a.compare, st, excl, opts):
            print((f"-- {label}\n" if label else "") + strip_comments(sql) + ";\n")
        return
    t0 = time.time()
    res = run_report(a.target, cfg, engine, a.start, a.end, a.compare, st, excl, opts)
    out = save(res, a.out, a.target, {"engine": engine, "start": a.start, "end": a.end, "compare": a.compare,
                                      "search_type": st, "excluded_days": excl, "options": opts, "seconds": round(time.time() - t0, 2)})
    show(res, out, a.json)


def _diff_overview(old_root, new_root):
    def load(root):
        for d in sorted(os.listdir(root), reverse=True):   # the newest overview in the folder
            if d.endswith("_overview"):
                return {r["source_table"]: r for r in csv.DictReader(open(os.path.join(root, d, "result.csv")))}
        return {}
    old, new = load(old_root), load(new_root)
    lines = []
    for t, r in new.items():
        if t in old:
            lines.append(f"- {t}: clicks/day {old[t]['clicks_per_day_now']} -> {r['clicks_per_day_now']}; "
                         f"impressions/day {old[t]['impressions_per_day_now']} -> {r['impressions_per_day_now']}; "
                         f"position {old[t]['position_now']} -> {r['position_now']}")
    return lines or ["- no overview in the previous refresh to compare"]


if __name__ == "__main__":
    main()
