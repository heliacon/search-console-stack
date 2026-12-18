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
  python3 -m toolkit.run pack runs/<dir> [--redact-queries]  one Markdown file to upload to an agent without data access
  python3 -m toolkit.run portfolio <report> --configs a.json,b.json --start ... --end ...   one table across sites
  python3 -m toolkit.run event add --date YYYY-MM-DD --what "..." [--kind site|break]      keep the timeline current
  python3 -m toolkit.run events sync [--write]            Google update dates from the Search Status Dashboard
  python3 -m toolkit.run alerts [--end D] [--alert-drop N]  recent days against same-weekday, seasonally scaled expectations
  python3 -m toolkit.run impact --start ... --end ...     each release, test, migration or update: after vs before, tested

SQLite runs in-process. BigQuery runs through the `bq` command line, signed in as the user, read-only: a dry run
first, a stop above cost_limit_gb, and --maximum_bytes_billed as a second guard. Every run writes a folder under
runs/ with result.csv, query.sql and manifest.json (parameters, windows, bytes, rows, query hash, notes)."""
import argparse, csv, datetime as dt, hashlib, io, json, os, re, sqlite3, subprocess, sys, time
from .dialect import Dialect
from .reports import REPORTS, days_sql, SITE, URL


def _read_json(path):
    with open(path) as file:
        return json.load(file)


def _read_csv(path):
    with open(path, newline='') as file:
        return list(csv.DictReader(file))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEXT_COLUMNS = {"key", "query", "url", "page", "segment", "query_class", "site_url", "period", "source_table", "level",
                "week_start", "day", "last_day", "year_month", "year", "week", "country", "device", "search_type", "name"}
STANDARD_SET = ["overview", "contribution", "query_classes", "reach", "outlier_days", "weekly"]


def load_config(path):
    if not os.path.exists(path):
        raise SystemExit(f"no config at {path}: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    cfg = _read_json(path)
    for required_key in ("site_url", "segments"):
        if required_key not in cfg:
            raise SystemExit(f"config is missing {required_key!r}")
    if str(cfg["site_url"]).startswith("<"):
        raise SystemExit("config site_url is still a placeholder: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    uses_host = any("{host}" in pattern for pattern in cfg["segments"].get("patterns", {}).values())
    if uses_host and (not cfg.get("host") or str(cfg["host"]).startswith("<")):
        raise SystemExit("config host is missing or a placeholder, and the segment patterns use {host}")
    if cfg.get("engine") == "bigquery" and str(cfg.get("project", "<")).startswith("<"):
        raise SystemExit("config engine is bigquery but project is a placeholder")
    return cfg


def _check_date(text, what):
    # The pattern is strict because newer Pythons' fromisoformat also accepts 20261102.
    valid = re.fullmatch(r"\d{4}-\d{2}-\d{2}", text or "")
    try:
        valid = valid and dt.date.fromisoformat(text)
    except ValueError:
        valid = None
    if not valid:
        raise SystemExit(f"{what} {text!r} is not a YYYY-MM-DD date")


def _known(report):
    """Refuses an unknown report. When the name is a playbook it says which command to use."""
    if report not in REPORTS:
        from .playbooks import PLAYBOOKS
        raise SystemExit(f"{report!r} is a playbook, not a report: use `ask {report}`" if report in PLAYBOOKS
                         else f"unknown report {report!r}; see `list`")


def windows(report, cfg, engine, start, end, compare, search_type, exclude, opts=None, shell=False):
    """Returns a list of (label, report sql, days sql, current, comparison). Ambiguous input is refused up front."""
    _known(report)
    if search_type.upper() == "ALL":
        raise SystemExit("one search type per result (for example WEB); ALL would mix web, image, video, news and Discover")
    _check_date(start, "--start")
    _check_date(end, "--end")
    for day in exclude:
        _check_date(day, "excluded day")
    grouping = (opts or {}).get("grouping")
    if grouping:
        if grouping.startswith("_") or grouping not in cfg.get("groupings", {}):
            raise SystemExit(f"no grouping {grouping!r} in the config (groupings: {', '.join(cfg.get('groupings', {})) or 'none'})")
        cfg = dict(cfg, segments=cfg["groupings"][grouping])
    spec, dialect, search_type_upper = REPORTS[report], Dialect(engine, cfg.get("project"), cfg.get("dataset"), shell), search_type.upper()
    try:
        plan = spec.plan(cfg, start, end, compare, dict(opts or {}, search_type=search_type_upper))
    except ValueError as error:
        raise SystemExit(str(error))
    if (opts or {}).get("query_grouping"):
        cfg = dict(cfg, _query_grouping=opts["query_grouping"])
    if (opts or {}).get("segment"):
        cfg = dict(cfg, _segment=opts["segment"])
    return [(label, spec.build(cfg, dialect, current, comparison, exclude, search_type_upper),
             days_sql(cfg, dialect, current, comparison, exclude, search_type_upper), current, comparison)
            for label, current, comparison in plan]


def build(report, cfg, engine, start, end, compare, search_type, exclude, opts=None):
    """The single-window form, kept for callers and tests. Returns (sql, days sql, current, comparison)."""
    _label, sql, days_query, current, comparison = windows(report, cfg, engine, start, end, compare, search_type, exclude, opts)[0]
    return sql, days_query, current, comparison


def strip_comments(sql):
    return "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))


def translate(sql, cfg, engine, sets=()):
    """A standard queries/*.sql report for this config and engine. It fills in the property and the table names and
    turns SQLite date functions into BigQuery ones."""
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    sql = strip_comments(sql)
    for pair in sets:
        old, new = pair.split("=", 1)
        sql = sql.replace(old, new)
    sql = sql.replace("'sc-domain:example.com'", dialect.string(cfg["site_url"]))
    # Table names with a project and dataset in front, then bare table names.
    sql = re.sub(r"`?[\w-]+\.[\w-]+\.(searchdata_(?:site|url)_impression)`?", lambda match: dialect.table(match.group(1)), sql)
    sql = re.sub(r"(?<![.`\w])(searchdata_(?:site|url)_impression)\b(?!`)", lambda match: dialect.table(match.group(1)), sql)
    if engine == "bigquery":
        sql = re.sub(r"DATE\(\s*data_date\s*,\s*'-6 days'\s*,\s*'weekday 1'\s*\)", "DATE_TRUNC(data_date, WEEK(MONDAY))", sql)
        sql = re.sub(r"strftime\(\s*'([^']+)'\s*,\s*data_date\s*\)", r"FORMAT_DATE('\1', data_date)", sql)
        sql = re.sub(r"\bis_anonymized_query\s*=\s*0\b", "is_anonymized_query = FALSE", sql)
        sql = re.sub(r"\bis_anonymized_query\s*=\s*1\b", "is_anonymized_query = TRUE", sql)
        leftover = re.findall(r"strftime|'weekday \d'|julianday|date\(\s*'now'", sql, re.I)
        if leftover:
            raise SystemExit(f"SQLite date functions left after translation: {leftover}")
    return sql


def run_sqlite(sql, cfg):
    path = os.path.join(ROOT, cfg.get("sqlite_db", "GSC-setup/gsc.db"))
    if not os.path.exists(path):
        raise SystemExit(f"no database at {path}: run a pull first, or fix sqlite_db in the config")
    connection = sqlite3.connect(path)
    connection.create_function("REGEXP", 2, lambda pattern, text: text is not None and re.search(pattern, text) is not None, deterministic=True)
    connection.row_factory = sqlite3.Row
    rows = [dict(row) for row in connection.execute(sql)]
    connection.close()
    return rows, None


def run_bigquery(sql, cfg):
    limit_bytes = int(float(cfg.get("cost_limit_gb", 20)) * 1e9)
    command = ["bq", "--quiet", f"--project_id={cfg['project']}", "query", "--use_legacy_sql=false"]
    dry_run = subprocess.run(command + ["--dry_run"], input=sql, capture_output=True, text=True)
    match = re.search(r"process (\d+) bytes", dry_run.stdout + dry_run.stderr)
    if dry_run.returncode != 0 or not match:
        raise SystemExit("dry run failed:\n" + (dry_run.stderr or dry_run.stdout)[-1500:])
    estimated_bytes = int(match.group(1))
    if estimated_bytes > limit_bytes:
        raise SystemExit(f"dry run: {estimated_bytes / 1e9:.1f} GB is above cost_limit_gb ({limit_bytes / 1e9:g} GB). Narrow the dates or raise the limit.")
    result = subprocess.run(command + ["--format=csv", "--max_rows=1000000", f"--maximum_bytes_billed={limit_bytes}"],
                            input=sql, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit("query failed:\n" + result.stderr[-1500:])
    return coerce(list(csv.DictReader(io.StringIO(result.stdout)))), estimated_bytes


def coerce(rows):
    """bq --format=csv returns text. Numbers become numbers again, except in text columns such as "007" and for nan
    or inf."""
    for row in rows:
        for column, value in row.items():
            if column in TEXT_COLUMNS or not re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]?\d+)?", value or ""):
                continue
            row[column] = int(value) if re.fullmatch(r"-?\d+", value) else float(value)
    return rows


def engine_of(cfg, engine):
    return engine or cfg.get("engine", "sqlite")


def runner_for(engine):
    return run_bigquery if engine == "bigquery" else run_sqlite


def run_report(report, cfg, engine, start, end, compare="previous", search_type="WEB", exclude=(), opts=None):
    """Returns a dict of label, rows, notes, sql, windows and bytes. Multi-window reports get a 'window' column."""
    _known(report)
    exclude = list(exclude)
    runner = runner_for(engine)
    spec = REPORTS[report]
    # Notes such as approximate counts describe the engine that ran.
    cfg = dict(cfg, engine=engine)
    all_rows, notes, queries, window_records, bytes_processed = [], [], [], [], 0
    for label, sql, days_query, current, comparison in windows(report, cfg, engine, start, end, compare, search_type, exclude, opts):
        sql, days_query = strip_comments(sql), strip_comments(days_query)
        raw, report_bytes = runner(sql, cfg)
        days_rows, days_bytes = runner(days_query, cfg)
        bytes_processed = None if report_bytes is None else bytes_processed + report_bytes + (days_bytes or 0)
        ndays = {}
        for row in days_rows:
            ndays.setdefault(row["source_table"], {})[row["period"]] = int(row["days"])
        error_text = None
        try:
            rows, window_notes = spec.derive(raw, cfg, current, comparison, exclude, ndays)
        except ValueError as error:
            if not label:
                raise SystemExit(str(error))
            rows, window_notes, error_text = [], [f"not measured: {error}"], str(error)
        if label:
            rows = [dict(window=label, **row) for row in rows]
            window_notes = [f"{label}: {note}" for note in window_notes]
        all_rows += rows
        notes += window_notes
        queries.append(sql)
        window_records.append({"label": label, "current": [str(current[0]), str(current[1])],
                               "comparison": [str(comparison[0]), str(comparison[1])],
                               "days_with_data": ndays, "error": error_text})
    first_window = window_records[0]
    # These reports read the current period only.
    current_only = report in ("brand_helper", "outlier_days", "weekly", "segment_helper")
    label = f"{report}; search type {search_type.upper()}; " + (
        f"{first_window['current'][0]}..{first_window['current'][1]}" if current_only and len(window_records) == 1 else
        f"current {first_window['current'][0]}..{first_window['current'][1]}; compared with {first_window['comparison'][0]}..{first_window['comparison'][1]} ({compare})"
        if len(window_records) == 1 else f"{len(window_records)} windows in {start}..{end}")
    if exclude:
        label += f"; excluded days {', '.join(exclude)}"
    return {"report": report, "label": label, "rows": all_rows, "notes": notes, "sql": "\n;\n".join(queries),
            "windows": window_records, "bytes_processed": bytes_processed}


def new_folder(out_root, name):
    """Create and return out_root/name, or name-2, name-3 ... when it exists. Creating the folder is the check, so two
    runs started in the same second, even at the same moment, never share one."""
    os.makedirs(out_root, exist_ok=True)
    base = os.path.join(out_root, name)
    folder, suffix = base, 1
    while True:
        try:
            os.makedirs(folder)
            return folder
        except FileExistsError:
            suffix += 1
            folder = f"{base}-{suffix}"


def save(res, out_root, name, extra):
    folder = new_folder(out_root, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "_" + name)
    rows = res["rows"]
    with open(os.path.join(folder, "result.csv"), "w", newline="") as file:
        if rows:
            columns = list(dict.fromkeys(column for row in rows for column in row))
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
    open(os.path.join(folder, "query.sql"), "w").write(res["sql"] + "\n")
    manifest = {key: res[key] for key in ("report", "label", "notes", "windows", "bytes_processed") if key in res}
    manifest.update(extra)
    manifest["rows"] = len(rows)
    manifest["query_sha256"] = hashlib.sha256(res["sql"].encode()).hexdigest()
    json.dump(manifest, open(os.path.join(folder, "manifest.json"), "w"), indent=2)
    return folder


def show(res, out, as_json):
    if as_json:
        print(json.dumps({"label": res["label"], "notes": res["notes"], "rows": res["rows"], "saved": out}, default=str))
        return
    print(res["label"])
    for note in res["notes"]:
        print("note:", note)
    rows = res["rows"]
    if rows:
        columns = list(dict.fromkeys(column for row in rows for column in row))
        print("\t".join(columns))
        for row in rows[:60]:
            print("\t".join("" if row.get(column) is None else str(row.get(column)) for column in columns))
        if len(rows) > 60:
            print(f"... {len(rows) - 60} more rows in result.csv")
    print(f"\nsaved: {os.path.relpath(out, ROOT)}")


def period_totals(cfg, engine, start, end, st):
    """Raw clicks and impressions in both tables, not per day, for the known-period checks."""
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    sql = "\n UNION ALL \n".join(
        f"SELECT '{table}' AS source_table, SUM(clicks) AS clicks, SUM(impressions) AS impressions FROM {dialect.table(table)} "
        f"WHERE site_url = {dialect.string(cfg['site_url'])} AND search_type = {dialect.string(st)} "
        f"AND data_date BETWEEN {dialect.date(start)} AND {dialect.date(end)}" for table in (SITE, URL))
    rows, _ = runner_for(engine)(sql, cfg)
    return {row["source_table"]: {"clicks": row["clicks"] or 0, "impressions": row["impressions"] or 0} for row in rows}


def latest_day(cfg, engine, st):
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    rows, _ = runner_for(engine)(f"SELECT {dialect.day_text('MAX(data_date)')} AS last_day FROM {dialect.table(SITE)} "
                                 f"WHERE site_url = {dialect.string(cfg['site_url'])} AND search_type = {dialect.string(st)}", cfg)
    if not rows or not rows[0]["last_day"]:
        raise SystemExit("no data for this property and search type")
    return str(rows[0]["last_day"])[:10]


def write_config(cfg, path):
    """Writes the config to a temporary file and moves it into place, so a crash part way through never leaves a
    broken config."""
    temporary_path = path + ".tmp"
    with open(temporary_path, "w") as file:
        json.dump(cfg, file, indent=2)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary_path, path)


DASHBOARD = "https://status.search.google.com/incidents.json"


def dashboard_updates(fetch=None):
    """Ranking updates from Google's Search Status Dashboard as a list of {type, start, end, name}."""
    import urllib.request
    data = fetch() if fetch else json.load(urllib.request.urlopen(DASHBOARD, timeout=30))
    out = []
    for incident in data:
        name = incident.get("external_desc", "")
        match = re.search(r"\d{4}\s+(.+?)\s+update", name, re.I)
        if incident.get("service_name") != "Ranking" or not match:
            continue
        update_name = match.group(1).lower()
        # For example "link spam" becomes spam and "product reviews" becomes reviews.
        update_type = next((label for label, word in (("core", "core"), ("spam", "spam"), ("discover", "discover"),
                                                      ("helpful", "helpful content"), ("reviews", "review"))
                            if word in update_name), update_name)
        out.append({"type": update_type, "start": incident["begin"][:10], "end": (incident.get("end") or "")[:10] or None,
                    "name": name, "source": "Search Status Dashboard"})
    return sorted(out, key=lambda update: update["start"])


def events_sync(cfg, path, write, fetch=None):
    """Pairs each dashboard update with the nearest config entry of the same type that starts within 21 days, then
    reports the differences and optionally writes them. Names and start months can differ: the "December 2026 core
    update" began on 24 Nov."""
    dashboard = dashboard_updates(fetch)
    configured = cfg.get("events", {}).get("google", [])
    parse_date = dt.date.fromisoformat
    candidates = sorted((abs((parse_date(config_update["start"]) - parse_date(dashboard_update["start"])).days), dashboard_index, config_index)
                        for dashboard_index, dashboard_update in enumerate(dashboard)
                        for config_index, config_update in enumerate(configured)
                        if config_update.get("type") == dashboard_update["type"]
                        and abs((parse_date(config_update["start"]) - parse_date(dashboard_update["start"])).days) <= 21)
    matched, used = {}, set()
    # The nearest pairs come first and each config entry is used once.
    for _distance, dashboard_index, config_index in candidates:
        if dashboard_index not in matched and config_index not in used:
            matched[dashboard_index] = config_index
            used.add(config_index)
    pairs = [(dashboard_update, configured[matched[dashboard_index]] if dashboard_index in matched else None)
             for dashboard_index, dashboard_update in enumerate(dashboard)]
    lines = []
    for dashboard_update, config_update in pairs:
        if not config_update:
            lines.append(f"missing in config: {dashboard_update['name']} {dashboard_update['start']}..{dashboard_update['end'] or 'ongoing'}")
        elif (config_update["start"], config_update.get("end")) != (dashboard_update["start"], dashboard_update["end"]):
            lines.append(f"dates differ: {dashboard_update['name']}: config {config_update['start']}..{config_update.get('end') or 'ongoing'}, "
                         f"dashboard {dashboard_update['start']}..{dashboard_update['end'] or 'ongoing'}")
    unmatched = [config_update for config_index, config_update in enumerate(configured) if config_index not in used]
    for config_update in unmatched:
        lines.append(f"in config, not on the dashboard: {config_update['type']} {config_update['start']} (kept; it may predate the dashboard's list)")
    print("\n".join(lines) or "config matches the dashboard")
    print(f"source: {DASHBOARD}, read {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}")
    if write:
        cfg.setdefault("events", {})["google"] = sorted(unmatched + dashboard, key=lambda update: update["start"])
        cfg["events"]["_note"] = (f"Google ranking updates from the Search Status Dashboard ({DASHBOARD}), synced {dt.date.today()}; "
                                  "entries without a source are earlier notes not on the dashboard.")
        write_config(cfg, path)
        print(f"wrote {len(dashboard)} dashboard updates to the config")


def dry_run_bytes(sql, cfg):
    dry_run = subprocess.run(["bq", "--quiet", f"--project_id={cfg['project']}", "query", "--use_legacy_sql=false", "--dry_run"],
                             input=sql, capture_output=True, text=True)
    match = re.search(r"process (\d+) bytes", dry_run.stdout + dry_run.stderr)
    if dry_run.returncode != 0 or not match:
        raise SystemExit("dry run failed:\n" + (dry_run.stderr or dry_run.stdout)[-800:])
    return int(match.group(1))


def estimate(playbook, cfg, engine, start, end, compare, st, excl, opts):
    from .playbooks import STEPS
    if engine != "bigquery":
        print("local SQLite copy: no query cost")
        return
    total, lines = 0, []
    for report, step_compare in STEPS[playbook]:
        for label, sql, days_query, _current, _comparison in windows(report, cfg, engine, start, end, step_compare or compare, st, excl, opts):
            query_bytes = dry_run_bytes(strip_comments(sql), cfg) + dry_run_bytes(strip_comments(days_query), cfg)
            total += query_bytes
            lines.append(f"  {report}{' ' + label if label else ''}: {query_bytes / 1e9:.2f} GB")
    print("\n".join(lines))
    print(f"total about {total / 1e9:.2f} GB before any data-dependent extra step "
          f"(for example an outlier sensitivity re-run); cost_limit_gb {cfg.get('cost_limit_gb', 20)} applies per query")


def portfolio(a):
    """The same report for several sites, one config each, in one table."""
    if not (a.target and a.start and a.end and a.configs):
        raise SystemExit("portfolio <report> --configs ... --start ... --end ...")
    paths = sorted(os.path.join(a.configs, name) for name in os.listdir(a.configs) if name.endswith(".json")) if os.path.isdir(a.configs) \
        else [path.strip() for path in a.configs.split(",") if path.strip()]
    rows, notes = [], []
    opts = {"day": a.day, "years": a.years, "grouping": a.grouping, "query_grouping": a.query_grouping, "segment": a.segment}
    extra_excluded = {day.strip() for day in a.exclude.split(",") if day.strip()}
    for path in paths:
        try:
            cfg = load_config(path)
            engine = engine_of(cfg, a.engine)
            search_type = (a.search_type or cfg.get("default_search_type", "WEB")).upper()
            res = run_report(a.target, cfg, engine, a.start, a.end, a.compare, search_type, sorted(set(cfg.get("exclude_days", [])) | extra_excluded), opts)
        except (SystemExit, Exception) as error:
            # One bad site never stops the others.
            notes.append(f"{path}: not measured ({error})")
            continue
        rows += [dict(site=cfg["site_url"], search_type=search_type, **row) for row in res["rows"]]
        notes += [f"{cfg['site_url']}: {note}" for note in res["notes"]]
    res = {"report": f"portfolio_{a.target}", "label": f"portfolio {a.target}; {len(paths)} sites; {a.start}..{a.end} ({a.compare})",
           "rows": rows, "notes": notes, "sql": "-- see each site's run", "bytes_processed": None}
    show(res, save(res, a.out, f"portfolio_{a.target}", {"configs": paths}), a.json)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="toolkit.run", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["list", "playbooks", "ask", "sql", "run", "sqlfile", "check", "record", "refresh", "render", "dashboard", "pack",
                                           "portfolio", "event", "events", "alerts", "impact"])
    parser.add_argument("target", nargs="?", help="report name, .sql file, or run folder")
    parser.add_argument("--config", default=os.path.join(HERE, "config.json"))
    parser.add_argument("--engine")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--compare", default="previous", choices=["previous", "yoy"])
    parser.add_argument("--search-type")
    parser.add_argument("--day")
    parser.add_argument("--years", type=int)
    parser.add_argument("--segment", help="segment_drill: the segment to look inside")
    parser.add_argument("--grouping", help="a named URL grouping from the config's groupings (default: segments)")
    parser.add_argument("--query-grouping", help="a named query grouping from the config's query_groups (default: the first)")
    parser.add_argument("--days", type=int, default=28, help="refresh: length of the latest period")
    parser.add_argument("--exclude", default="", help="comma-separated YYYY-MM-DD days to leave out (named and justified)")
    parser.add_argument("--set", action="append", default=[], help="sqlfile: replace text OLD=NEW (dates, url pattern)")
    parser.add_argument("--label", default="", help="record: a name for the known period")
    parser.add_argument("--json", action="store_true", help="print the result as JSON (for agents)")
    parser.add_argument("--configs", help="portfolio: comma-separated config files, or a folder of *.json configs")
    parser.add_argument("--date")
    parser.add_argument("--what")
    parser.add_argument("--kind", default="site", help="event add: release, test, migration, content, tracking, algo ... or 'break' for a known break")
    parser.add_argument("--confidence", default="reported")
    parser.add_argument("--serve", action="store_true", help="dashboard: serve it on 127.0.0.1, rebuilt from the data when opened")
    parser.add_argument("--port", type=int, default=8765, help="dashboard --serve: the port (0 picks a free one)")
    parser.add_argument("--max-age", type=float, help="dashboard --serve: minutes before a rebuild (default 0 on SQLite, 60 on BigQuery)")
    parser.add_argument("--redact-queries", action="store_true", help="pack: replace query text with labels and leave the SQL out")
    parser.add_argument("--write", action="store_true", help="events sync: write the dashboard dates into the config")
    parser.add_argument("--alert-drop", type=float, help="refresh: alert when a segment's clicks per day fall by at least this %% (your threshold)")
    parser.add_argument("--estimate", action="store_true", help="ask: dry-run the playbook's queries and report the total size first")
    parser.add_argument("--recent-days", type=int, default=7, help="alerts: the recent days checked")
    parser.add_argument("--baseline-weeks", type=int, default=8, help="alerts: weeks of same-weekday baseline before them")
    parser.add_argument("--impact-days", type=int, default=14, help="impact: days after each event against the same number before")
    parser.add_argument("--alert-min-clicks", type=float, default=0, help="refresh: only alert on segments with at least this many clicks per day before (your floor)")
    parser.add_argument("--out", default=os.path.join(ROOT, "runs"))
    args = parser.parse_args(argv)

    if args.action == "list":
        for name, report in REPORTS.items():
            print(f"{name:16} {report.what}")
        return
    if args.action == "playbooks":
        from .playbooks import PLAYBOOKS, QUESTIONS
        for name, what in PLAYBOOKS.items():
            print(f"{name:15} {what}\n{'':15} questions: " + " | ".join(QUESTIONS[name]))
        return
    if args.action == "pack":
        if not args.target:
            parser.error("pack needs a run folder, for example runs/<time>_ask-traffic_change")
        from .pack import pack
        print(pack(args.target, args.redact_queries))
        return
    if args.action == "render":
        if not args.target:
            parser.error("render needs a run folder, for example runs/<time>_ask-traffic_change")
        from .render import render
        print(render(args.target, load_config(args.config) if os.path.exists(args.config) else None))
        return
    if args.action == "portfolio":
        return portfolio(args)
    if args.action == "dashboard" and args.target:
        from .dashboard import dashboard
        print(dashboard(args.target, load_config(args.config) if os.path.exists(args.config) else None))
        return
    cfg = load_config(args.config)
    engine = engine_of(cfg, args.engine)
    if args.action == "event":
        if args.target != "add" or not (args.date and args.what):
            parser.error('event add --date YYYY-MM-DD --what "..." [--kind site|break]')
        _check_date(args.date, "--date")
        key = "known_breaks" if args.kind == "break" else "site_events"
        if any(event.get("date") == args.date and event.get("what") == args.what for event in cfg.get(key, [])):
            print(f"already in {key}: {args.date} {args.what}")
            return
        cfg.setdefault(key, []).append({"date": args.date, "what": args.what, "kind": args.kind, "confidence": args.confidence,
                                        "added": dt.date.today().isoformat()})
        cfg[key] = sorted((event for event in cfg[key] if not str(event.get("date", "")).startswith("<")), key=lambda event: event["date"])
        write_config(cfg, args.config)
        print(f"added to {key}: {args.date} {args.what}")
        return
    if args.action == "events":
        if args.target != "sync":
            parser.error("events sync [--write]")
        return events_sync(cfg, args.config, args.write)
    if args.action in ("alerts", "impact"):
        from . import monitor
        monitor_search_type = (args.search_type or cfg.get("default_search_type", "WEB")).upper()
        fetch = lambda range_start, range_end: run_report("daily_segments", cfg, engine, range_start, range_end, "previous", monitor_search_type,
                                                          sorted(set(cfg.get("exclude_days", []))), {"grouping": args.grouping})["rows"]
        if args.action == "alerts":
            end = args.end or latest_day(cfg, engine, monitor_search_type)
            rows, notes = monitor.alerts(fetch, cfg, end, args.recent_days, args.baseline_weeks, args.alert_drop, args.alert_min_clicks)
        else:
            if not (args.start and args.end):
                parser.error("impact needs --start and --end (the range the events fall in)")
            rows, notes = monitor.event_impact(fetch, cfg, args.start, args.end, args.impact_days)
        res = {"report": args.action, "label": f"{args.action}; search type {monitor_search_type}", "rows": rows, "notes": notes,
               "sql": "-- daily_segments", "bytes_processed": None}
        saved_folder = save(res, args.out, args.action, {"engine": engine})
        show(res, saved_folder, args.json)
        if args.action == "alerts" and any(row["alert"] for row in rows):
            raise SystemExit(3)
        return
    search_type = (args.search_type or cfg.get("default_search_type", "WEB")).upper()
    excluded = sorted(set(cfg.get("exclude_days", [])) | {day.strip() for day in args.exclude.split(",") if day.strip()})
    opts = {"day": args.day, "years": args.years, "grouping": args.grouping, "query_grouping": args.query_grouping, "segment": args.segment}

    if args.action == "sqlfile":
        if not args.target or not os.path.exists(args.target):
            parser.error("sqlfile needs a path to a .sql report")
        sql = translate(open(args.target).read(), cfg, engine, args.set)
        rows, bytes_processed = runner_for(engine)(sql, cfg)
        res = {"report": os.path.basename(args.target), "label": f"{args.target}; engine {engine}; replacements {args.set or 'none'}",
               "rows": rows, "notes": ["dates and url patterns are the file's own unless replaced with --set"], "sql": sql,
               "bytes_processed": bytes_processed}
        show(res, save(res, args.out, "sqlfile_" + os.path.basename(args.target)[:-4], {"engine": engine}), args.json)
        return

    if args.action in ("check", "record"):
        if args.action == "record":
            if not (args.start and args.end):
                parser.error("record needs --start and --end")
            _check_date(args.start, "--start")
            _check_date(args.end, "--end")
            if args.end < args.start:
                raise SystemExit("--end is before --start")
            totals = period_totals(cfg, engine, args.start, args.end, search_type)
            cfg.setdefault("known_periods", []).append({"label": args.label or f"{args.start}..{args.end}", "start": args.start, "end": args.end,
                                                        "search_type": search_type, "engine": engine, "totals": totals,
                                                        "recorded": dt.date.today().isoformat()})
            write_config(cfg, args.config)
            print(f"recorded {args.start}..{args.end} ({search_type}): {totals}")
            return
        known_periods = cfg.get("known_periods", [])
        if not known_periods:
            raise SystemExit("no known_periods in the config: add one with `record`")
        changed_count = 0
        for known in known_periods:
            current_totals = period_totals(cfg, engine, known["start"], known["end"], known["search_type"])
            unchanged = current_totals == known["totals"]
            changed_count += not unchanged
            same_engine = known.get("engine", engine) == engine
            print(f"{'ok     ' if unchanged else 'CHANGED'} {known['label']} ({known['search_type']}): recorded {known['totals']} now {current_totals}"
                  + ("" if same_engine else f" [recorded on {known.get('engine')}, checked on {engine}: a difference may be the copy, not the data]"))
        if changed_count:
            raise SystemExit(f"{changed_count} known period(s) changed: find out why before reporting new numbers")
        return

    if args.action == "refresh":
        end = latest_day(cfg, engine, search_type)
        start = (dt.date.fromisoformat(end) - dt.timedelta(days=args.days - 1)).isoformat()
        tag = f"{search_type}-{args.days}d"
        earlier_refreshes = sorted(folder for folder in (os.listdir(args.out) if os.path.isdir(args.out) else [])
                                   if re.fullmatch(rf"refresh-\d{{4}}-\d\d-\d\d-{re.escape(tag)}(-\d{{6}})?", folder) and folder < f"refresh-{end}-{tag}")
        output_folder = os.path.join(args.out, f"refresh-{end}-{tag}")
        if os.path.exists(output_folder):
            # A second refresh on the same day gets the time added.
            output_folder += "-" + dt.datetime.now().strftime("%H%M%S")
        os.makedirs(output_folder)
        summary = [f"# Refresh {start}..{end} (search type {search_type}), compared with the previous {args.days} days", ""]
        alert_lines = []
        for name in STANDARD_SET:
            res = run_report(name, cfg, engine, start, end, "previous", search_type, excluded)
            saved_folder = save(res, output_folder, name, {"engine": engine, "start": start, "end": end})
            summary.append(f"- {name}: {len(res['rows'])} rows ({os.path.basename(saved_folder)})" + "".join(f"\n  - note: {note}" for note in res["notes"]))
        if args.alert_drop is not None:
            from . import monitor
            fetch = lambda range_start, range_end: run_report("daily_segments", cfg, engine, range_start, range_end, "previous", search_type, excluded)["rows"]
            alert_rows, alert_notes = monitor.alerts(fetch, cfg, end, args.recent_days, args.baseline_weeks, args.alert_drop, args.alert_min_clicks)
            save({"report": "alerts", "label": "alerts", "rows": alert_rows, "notes": alert_notes, "sql": "-- daily_segments", "bytes_processed": None},
                 output_folder, "alerts", {"engine": engine})
            # Segments the previous refresh of the same search type and length already alerted on.
            alerted_before = set()
            if earlier_refreshes:
                previous_folder = os.path.join(args.out, earlier_refreshes[-1])
                for entry in os.listdir(previous_folder):
                    if entry.endswith("_alerts") and os.path.getsize(os.path.join(previous_folder, entry, "result.csv")):
                        alerted_before |= {row["segment"] for row in _read_csv(os.path.join(previous_folder, entry, "result.csv")) if row["alert"] == "True"}
            alert_lines = [("ONGOING (also alerted in " + earlier_refreshes[-1] + ") " if row["segment"] in alerted_before else "NEW ")
                           + f"{row['segment']}: {row['recent_clicks']} clicks in the last {args.recent_days} days against {row['expected_clicks']} expected "
                           f"({row['deviation_pct']}%, p={row['p']}; seasonal adjustment {row['seasonal_adjustment']})"
                           + (f"; events near: {row['events_near']}" if row["events_near"] else "") for row in alert_rows if row["alert"]]
        if earlier_refreshes:
            summary += ["", f"## Changes since {earlier_refreshes[-1]} (same search type and length)", ""] + _diff_overview(os.path.join(args.out, earlier_refreshes[-1]), output_folder)
        if args.alert_drop is not None:
            summary += ["", f"## Alerts (threshold: a fall of {abs(args.alert_drop):g}% or more, set by you)", ""] + ([f"- ALERT {line}" for line in alert_lines] or ["- none"])
        open(os.path.join(output_folder, "SUMMARY.md"), "w").write("\n".join(summary) + "\n")
        print("\n".join(summary))
        print(f"\nsaved: {os.path.relpath(output_folder, ROOT)}")
        if alert_lines:
            # A non-zero exit tells a scheduler there are alerts. Everything is saved before it.
            raise SystemExit(3)
        return

    if args.action == "dashboard":
        # The dashboard runs its own fixed set of reports, so every panel has data whatever a playbook would decide.
        from .dashboard import dashboard, serve, REPORTS_USED
        if bool(args.start) != bool(args.end):
            parser.error("dashboard needs both --start and --end, or neither for the latest 28 days")
        fixed_dates = bool(args.start and args.end)

        def build():
            # Without dates, every build looks for the latest day again, so a served page follows new data.
            end = args.end if fixed_dates else latest_day(cfg, engine, search_type)
            start = args.start if fixed_dates else (dt.date.fromisoformat(end) - dt.timedelta(days=27)).isoformat()
            # A served page rebuilds often, so it keeps only its latest build, under runs/dashboard_live.
            root = os.path.join(args.out, "dashboard_live") if args.serve else args.out
            output_folder = new_folder(root, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "_dashboard")
            for report in REPORTS_USED:
                result = run_report(report, cfg, engine, start, end, args.compare, search_type, excluded, opts)
                save(result, output_folder, report, {"engine": engine, "start": start, "end": end, "compare": args.compare})
            page = dashboard(output_folder, cfg)
            if args.serve:
                import shutil
                for name in os.listdir(root):
                    if re.search(r"_dashboard(-\d+)?$", name) and os.path.join(root, name) != output_folder:
                        shutil.rmtree(os.path.join(root, name), ignore_errors=True)
            return page
        if args.serve:
            on_bigquery = engine == "bigquery"
            return serve(build, port=args.port, max_age_minutes=args.max_age if args.max_age is not None else (60 if on_bigquery else 0),
                         min_refresh_minutes=5 if on_bigquery else 0)
        print(build())
        return
    if args.action == "ask":
        from .playbooks import PLAYBOOKS, run_playbook
        if args.target not in PLAYBOOKS:
            from .reports import REPORTS as known_reports
            parser.error(f"{args.target!r} is a report, not a playbook: use `run {args.target}`" if args.target in known_reports
                         else f"unknown playbook {args.target!r}; see `playbooks`")
        if not (args.start and args.end):
            parser.error("ask needs --start and --end")
        if args.estimate:
            return estimate(args.target, cfg, engine, args.start, args.end, args.compare, search_type, excluded, opts)
        output_folder = new_folder(args.out, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + f"_ask-{args.target}")

        def run(report, start, end, compare="previous", exclude=(), **report_opts):
            res = run_report(report, cfg, engine, start, end, compare, search_type, sorted(set(excluded) | set(exclude)), dict(opts, **report_opts))
            res["folder"] = os.path.relpath(save(res, output_folder, report, {"engine": engine, "start": start, "end": end, "compare": compare}), ROOT)
            return res
        findings = run_playbook(args.target, {"run": run, "start": args.start, "end": args.end, "compare": args.compare, "search_type": search_type,
                                              "cfg": cfg, "exclude": excluded, "engine": engine})
        open(os.path.join(output_folder, "FINDINGS.md"), "w").write(findings.markdown())
        json.dump({"playbook": args.target, "title": findings.title, "findings": [{"text": text, "source": source} for text, source in findings.items],
                   "limits": findings.limits, "runs": findings.sources}, open(os.path.join(output_folder, "findings.json"), "w"), indent=2)
        print(json.dumps({"title": findings.title, "findings": findings.items, "limits": findings.limits, "saved": output_folder}) if args.json else findings.markdown())
        if not args.json:
            print(f"saved: {os.path.relpath(output_folder, ROOT)}")
        return

    if not (args.target and args.start and args.end):
        parser.error("report, --start and --end are required")
    if args.action == "sql":
        for label, sql, days_query, _current, _comparison in windows(args.target, cfg, engine, args.start, args.end, args.compare, search_type, excluded, opts, shell=True):
            print((f"-- {label}\n" if label else "") + "-- the report: sums for each period\n" + strip_comments(sql) + ";\n\n"
                  "-- days with data in each period and table: divide the sums by these for per-day values\n" + strip_comments(days_query) + ";\n")
        return
    started = time.time()
    res = run_report(args.target, cfg, engine, args.start, args.end, args.compare, search_type, excluded, opts)
    saved_folder = save(res, args.out, args.target, {"engine": engine, "start": args.start, "end": args.end, "compare": args.compare,
                                                     "search_type": search_type, "excluded_days": excluded, "options": opts,
                                                     "seconds": round(time.time() - started, 2)})
    show(res, saved_folder, args.json)


def _diff_overview(old_root, new_root):
    def load(root):
        # The newest overview in the folder comes first.
        for folder in sorted(os.listdir(root), reverse=True):
            if folder.endswith("_overview"):
                return {row["source_table"]: row for row in _read_csv(os.path.join(root, folder, "result.csv"))}
        return {}
    old, new = load(old_root), load(new_root)
    lines = []
    for table, row in new.items():
        if table in old:
            lines.append(f"- {table}: clicks/day {old[table]['clicks_per_day_now']} -> {row['clicks_per_day_now']}; "
                         f"impressions/day {old[table]['impressions_per_day_now']} -> {row['impressions_per_day_now']}; "
                         f"position {old[table]['position_now']} -> {row['position_now']}")
    return lines or ["- no overview in the previous refresh to compare"]


if __name__ == "__main__":
    main()
