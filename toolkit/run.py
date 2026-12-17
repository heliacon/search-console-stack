"""Run a named report the same way every time.

  python3 -m toolkit.run list
  python3 -m toolkit.run sql <report> --start 2026-11-01 --end 2026-11-28 [--compare previous|yoy]
  python3 -m toolkit.run run <report> --start 2026-11-01 --end 2026-11-28 [--compare previous|yoy]
        [--config toolkit/config.json] [--engine sqlite|bigquery] [--search-type WEB|ALL|...] [--exclude 2026-11-03,...]

SQLite runs in-process. BigQuery runs through the `bq` command line, signed in as the user, read-only: a dry run
first, a stop above cost_limit_gb, and --maximum_bytes_billed as a second guard. Every run writes
runs/<time>_<report>/ with result.csv, query.sql and manifest.json (parameters, bytes, rows, query hash, notes)."""
import argparse, csv, datetime as dt, hashlib, io, json, os, re, sqlite3, subprocess, sys, time
from .dialect import Dialect
from .reports import REPORTS, days_sql, periods

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load_config(path):
    cfg = json.load(open(path))
    for k in ("site_url", "segments"):
        if k not in cfg: raise SystemExit(f"config is missing {k!r}")
    if str(cfg["site_url"]).startswith("<"):
        raise SystemExit("config site_url is still a placeholder: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    uses_host = any("{host}" in p for p in cfg["segments"].get("patterns", {}).values())
    if uses_host and (not cfg.get("host") or str(cfg["host"]).startswith("<")):
        raise SystemExit("config host is missing or a placeholder, and the segment patterns use {host}")
    return cfg


def build(report, cfg, engine, start, end, compare, search_type, exclude):
    """-> (report sql, days sql, current period, comparison period). Refuses ambiguous input up front."""
    if report not in REPORTS: raise SystemExit(f"unknown report {report!r}; see `list`")
    if search_type.upper() == "ALL":
        raise SystemExit("one search type per result (for example WEB); ALL would mix web, image, video, news and Discover")
    for x in exclude:   # strict: newer Pythons' fromisoformat also accepts 20261102 and week dates
        ok = re.fullmatch(r"\d{4}-\d{2}-\d{2}", x)
        try: ok = ok and dt.date.fromisoformat(x)
        except ValueError: ok = None
        if not ok: raise SystemExit(f"excluded day {x!r} is not a YYYY-MM-DD date")
    d = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    try: a, b = periods(start, end, compare, cfg)
    except ValueError as e: raise SystemExit(str(e))
    return (REPORTS[report][0](cfg, d, a, b, exclude, search_type.upper()),
            days_sql(cfg, d, a, b, exclude, search_type.upper()), a, b)


def strip_comments(sql):
    return "\n".join(l for l in sql.splitlines() if not l.lstrip().startswith("--"))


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
    rows = list(csv.DictReader(io.StringIO(res.stdout)))
    for r in rows:                                       # bq --format=csv returns text: numbers back to numbers
        for k, v in r.items():
            try: r[k] = int(v)
            except ValueError:
                try: r[k] = float(v)
                except ValueError: pass
    return rows, nbytes


def main(argv=None):
    ap = argparse.ArgumentParser(prog="toolkit.run")
    ap.add_argument("action", choices=["list", "sql", "run"])
    ap.add_argument("report", nargs="?")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--engine")
    ap.add_argument("--start"); ap.add_argument("--end")
    ap.add_argument("--compare", default="previous", choices=["previous", "yoy"])
    ap.add_argument("--search-type")
    ap.add_argument("--exclude", default="", help="comma-separated ISO dates to leave out (named and justified)")
    ap.add_argument("--out", default=os.path.join(ROOT, "runs"))
    a = ap.parse_args(argv)
    if a.action == "list":
        for k, (_s, _d, what) in REPORTS.items(): print(f"{k:14} {what}")
        return
    if not (a.report and a.start and a.end): ap.error("report, --start and --end are required")
    cfg = load_config(a.config)
    engine = a.engine or cfg.get("engine", "sqlite")
    st = (a.search_type or cfg.get("default_search_type", "WEB")).upper()
    excl = sorted(set(cfg.get("exclude_days", [])) | {x.strip() for x in a.exclude.split(",") if x.strip()})
    sql, dsql, p_now, p_prev = build(a.report, cfg, engine, a.start, a.end, a.compare, st, excl)
    sql, dsql = strip_comments(sql), strip_comments(dsql)
    if a.action == "sql":
        print(sql); return
    t0 = time.time()
    runner = run_bigquery if engine == "bigquery" else run_sqlite
    raw, nbytes = runner(sql, cfg)
    draw, dbytes = runner(dsql, cfg)
    ndays = {}
    for r in draw: ndays.setdefault(r["source_table"], {})[r["period"]] = int(r["days"])
    nbytes = None if nbytes is None else nbytes + (dbytes or 0)
    try: rows, notes = REPORTS[a.report][1](raw, cfg, p_now, p_prev, excl, ndays)
    except ValueError as e: raise SystemExit(str(e))
    label = f"search type {st}; current {p_now[0]}..{p_now[1]}; compared with {p_prev[0]}..{p_prev[1]} ({a.compare})"
    if excl: label += f"; excluded days {', '.join(excl)}"
    out = os.path.join(a.out, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "_" + a.report)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "result.csv"), "w", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    open(os.path.join(out, "query.sql"), "w").write(sql + "\n")
    json.dump({"report": a.report, "engine": engine, "label": label, "start": a.start, "end": a.end, "compare": a.compare,
               "search_type": st, "excluded_days": excl, "days_with_data": ndays, "bytes_processed": nbytes, "rows": len(rows),
               "seconds": round(time.time() - t0, 2), "query_sha256": hashlib.sha256(sql.encode()).hexdigest(),
               "notes": notes}, open(os.path.join(out, "manifest.json"), "w"), indent=2)
    print(label)
    for n in notes: print("note:", n)
    if rows:
        cols = list(rows[0].keys())
        print("\t".join(cols))
        for r in rows[:50]: print("\t".join("" if r[c] is None else str(r[c]) for c in cols))
    print(f"\nsaved: {os.path.relpath(out, ROOT)}")


if __name__ == "__main__":
    main()
