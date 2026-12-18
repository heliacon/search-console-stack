"""The HTML report: every chart type renders from real run folders on the synthetic history, with the labels that
carry its meaning without colour (signed values, off-scale markers, captions)."""
import csv, json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from test_playbooks import make_history  # noqa: E402
from test_toolkit import CFG  # noqa: E402


class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        make_history(str(t / "h.db")); cfg = str(t / "config.json")
        pathlib.Path(cfg).write_text(json.dumps(dict(CFG, sqlite_db=str(t / "h.db"))))
        go = lambda *a: subprocess.run([sys.executable, "-m", "toolkit.run", *a, "--config", cfg, "--json"], cwd=ROOT,
                                       capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
        folder = json.loads(go("ask", "diagnose", "--start", "2026-11-10", "--end", "2026-11-30", "--out", str(t / "runs")))["saved"]
        for r in ("update_drivers", "page_lifecycle", "countries"):
            go("run", r, "--start", "2026-10-01", "--end", "2026-11-30", "--out", folder)
        out = subprocess.run([sys.executable, "-m", "toolkit.run", "render", folder], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.folder = pathlib.Path(folder)
        cls.page = pathlib.Path(out.stdout.strip().splitlines()[-1]).read_text()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_chart_type_is_drawn(self):
        for label in ("Waterfall of clicks per day by segment", "Clicks per day: current period and comparison period by day",
                      "Every day of each period on one clicks axis",
                      "Change in percentage points of CTR by part",
                      "Daily clicks, depth1", "change before against change inside", "class=tiles"):
            self.assertIn(label, self.page)

    def test_falls_are_signed_with_a_real_minus(self):
        self.assertIn(">−20.3<", self.page)                        # depth1 -20.29 clicks/day in the waterfall
        self.assertIn(">−10.273<", self.page)                       # CTR at the same position, in percentage points

    def test_an_outlier_day_is_marked_off_the_scale_not_squashing_the_others(self):
        self.assertIn("▸ 315", self.page)                          # the 2026-10-20 spike (300 + 15)

    def test_tables_scroll_by_keyboard_inside_a_main_landmark(self):
        # BUG-1226: accesslint found scroll regions keyboard users could not reach and no main landmark
        from toolkit.render import table
        html = table([{"a": 1, "b": 2}], label="Table: x")
        self.assertIn("tabindex=0", html); self.assertIn("role=region", html); self.assertIn("aria-label='Table: x'", html)
        self.assertIn("<main>", self.page); self.assertIn("</main>", self.page)
        self.assertIn(":focus-visible", self.page)

    def test_charts_and_long_words_fit_a_phone_width(self):
        # BUG-1230: fixed-width charts and unwrapped URLs made the page scroll sideways at 420px
        self.assertIn("svg{max-width:100%;height:auto}", self.page)
        self.assertIn("overflow-wrap:anywhere", self.page)

    def test_sections_are_titled_by_their_question(self):
        self.assertIn("Which page segments drove the change?<span class=rid>contribution</span>", self.page)
        self.assertIn("Is the change bigger than the day-to-day spread?<span class=rid>daily_both</span>", self.page)
        self.assertNotIn("<h2>contribution</h2>", self.page)

    def test_another_period_says_so_in_its_title(self):
        from toolkit.render import _period_note
        last_year = {"windows": [{"current": ["2025-11-11", "2025-12-01"]}], "label": ""}
        self.assertEqual(_period_note(last_year, ("2026-11-10", "2026-11-30")), "Last year, for comparison (2025-11-11 to 2025-12-01): ")
        self.assertEqual(_period_note({"windows": [{"current": ["2026-11-10", "2026-11-30"]}], "label": "x; excluded days 2026-11-12"},
                                      ("2026-11-10", "2026-11-30")), "without the outlier days: ")
        self.assertEqual(_period_note({"windows": [{"current": ["2026-11-10", "2026-11-30"]}], "label": ""}, ("2026-11-10", "2026-11-30")), "")
        self.assertEqual(_period_note({"windows": [{"current": ["2026-10-20", "2026-11-09"]}], "label": ""}, ("2026-11-10", "2026-11-30"),
                                      ("2026-10-20", "2026-11-09")), "The comparison period (2026-10-20 to 2026-11-09): ")

    def test_chart_data_beside_each_chart(self):
        daily = next(path for path in self.folder.iterdir() if path.name.endswith("_daily_both"))
        rows = list(csv.DictReader(open(daily / "chart.csv")))
        self.assertEqual({row["period"] for row in rows}, {"current", "comparison"})
        self.assertEqual(rows[0]["day_number"], "1")
        spec = json.loads((daily / "chart.vl.json").read_text())
        self.assertEqual(spec["data"]["url"], "chart.csv")
        self.assertEqual(spec["encoding"]["x"]["field"], "day_number")
        contribution = next(path for path in self.folder.iterdir() if path.name.endswith("_contribution"))
        changes = list(csv.DictReader(open(contribution / "chart.csv")))
        self.assertEqual(sorted(row["name"] for row in changes), ["depth1", "depth2"])
        self.assertIn("Chart data:", self.page)

    def test_movers_get_before_and_after_arrows(self):
        from toolkit.render import arrows
        rows = [dict(level="page", key=f"https://example.com/p{n}", clicks_per_day_prev=10, clicks_per_day_now=10 + change,
                     clicks_change_per_day=change) for n, change in enumerate((5, -4, 3, -2))]
        svg = arrows(rows)
        self.assertIn("Clicks per day before and now for the top pages", svg)
        self.assertEqual(svg.count("marker-end='url(#ah"), 4)
        self.assertIn(">/p0<", svg)                                 # paths, not full URLs
        self.assertEqual(arrows(rows[:2]), "")                     # two rows: the table says it better
        self.assertNotEqual(arrows(rows).split("marker id=")[1][:5], svg.split("marker id=")[1][:5])   # unique ids per chart

    def test_a_missing_day_does_not_shift_the_comparison(self):
        # BUG-1236: days are paired by date, so a missing comparison day leaves a gap instead of shifting the rest
        from toolkit.render import chart_data, daily
        import datetime as dt
        day = lambda base, n: (dt.date.fromisoformat(base) + dt.timedelta(days=n)).isoformat()
        rows = [dict(period="now", day=day("2026-11-03", n), clicks=10 + n, impressions=100, position_sum=0) for n in range(28)]
        rows += [dict(period="prev", day=day("2026-10-06", n), clicks=50 + n, impressions=100, position_sum=0) for n in range(28) if n != 2]
        window = {"current": ["2026-11-03", "2026-11-30"], "comparison": ["2026-10-06", "2026-11-02"]}
        page = daily(rows, (), window)
        self.assertIn("2026-11-06   13\\n2026-10-09   53", page)          # day 4 of each period, both by date
        with tempfile.TemporaryDirectory() as t:
            chart_data(t, "daily_both", rows, window)
            data = list(csv.DictReader(open(pathlib.Path(t) / "chart.csv")))
        third = [row for row in data if row["day_number"] == "3"]
        self.assertEqual({row["date"]: row["clicks"] for row in third}, {"2026-10-08": "", "2026-11-05": "12.0"})

    def test_the_headline_window_does_not_depend_on_hash_order(self):
        # BUG-1236: a tie between two windows picks the latest, whatever the process's hash seed
        import os, shutil
        with tempfile.TemporaryDirectory() as t:
            for n, window in enumerate((["2026-11-03", "2026-11-30"], ["2026-11-03", "2026-11-30"], ["2025-11-04", "2025-12-01"], ["2025-11-04", "2025-12-01"])):
                run = pathlib.Path(t) / f"r{n}_reach"
                run.mkdir()
                (run / "manifest.json").write_text(json.dumps({"report": "reach", "label": "reach", "windows": [{"current": window}]}))
            titles = set()
            for seed in ("1", "2", "3", "4"):
                subprocess.run([sys.executable, "-m", "toolkit.run", "render", t], cwd=ROOT, check=True, capture_output=True,
                               env={**os.environ, "PYTHONHASHSEED": seed})
                titles.add((pathlib.Path(t) / "report.html").read_text().count("Last year, for comparison (2025-11-04 to 2025-12-01)"))
            self.assertEqual(titles, {2})

    def test_two_rows_get_a_table_not_a_chart(self):
        self.assertNotIn("Change in clicks/day by device", self.page)   # the fixture has two devices
        self.assertIn("DESKTOP", self.page)

    def test_key_columns_do_not_wrap(self):
        self.assertIn("td:first-child{white-space:nowrap}", self.page)

    def test_no_external_requests(self):
        self.assertNotRegex(self.page, r"(src|href)=['\"]?https?://")


class Dashboard(unittest.TestCase):
    def test_the_dashboard_shows_the_latest_data_or_a_chosen_period(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
            cfg = str(t / "demo" / "config.json")
            run = lambda *a: subprocess.run([sys.executable, "-m", "toolkit.run", "dashboard", *a, "--config", cfg, "--out", str(t / "runs")],
                                            cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
            latest = pathlib.Path(run()).read_text()
            self.assertIn("2026-11-03 to 2026-11-30", latest)            # the demo ends 2026-11-30: the latest 28 days
            page = pathlib.Path(run("--start", "2026-11-10", "--end", "2026-11-30")).read_text()
            for title in ("Clicks per day", "Impressions per day", "CTR", "Average position", "What drove the change",
                          "Ranking or presentation", "Top queries", "Pages that gained and lost most", "Queries that gained and lost most", "Top pages"):
                self.assertIn(title, page)
            self.assertIn("google core update: 2026-11-10 to 2026-11-24", page)   # an update band and its marker
            self.assertIn("class=outlier", page)                               # the 315-click day sits outside the scale
            self.assertIn("beyond normal variation", page)                     # the clicks change is tested
            self.assertNotRegex(page, r"(src|href)=['\"]?https?://")


class DashboardServer(unittest.TestCase):
    def test_serve_answers_only_this_machine_and_refreshes_only_from_its_own_page(self):
        import http.client, re
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
            server = subprocess.Popen([sys.executable, "-m", "toolkit.run", "dashboard", "--serve", "--port", "0",
                                       "--config", str(t / "demo" / "config.json"), "--out", str(t / "runs")],
                                      cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                port = int(re.search(r"http://127\.0\.0\.1:(\d+)/", server.stdout.readline()).group(1))

                def request(method, path, headers=None):
                    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
                    connection.request(method, path, headers=headers or {})
                    response = connection.getresponse()
                    return response.status, dict(response.getheaders()), response.read().decode()
                status, headers, page = request("GET", "/")
                self.assertEqual(status, 200)
                self.assertIn("2026-11-03 to 2026-11-30", page)                  # the latest 28 days of the demo
                self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
                self.assertIn("action='/refresh'", page)
                own = {"Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": "same-origin"}
                self.assertEqual(request("POST", "/refresh", own)[0], 303)
                for _ in range(3):
                    request("GET", "/")
                self.assertIn("frame-ancestors", request("HEAD", "/")[1].get("Content-Security-Policy", ""))   # 501 with headers
                self.assertEqual(len(list((t / "runs" / "dashboard_live").iterdir())), 1)   # earlier builds removed
                # DNS rebinding: a request addressed to another name is refused, and so is another site's refresh.
                self.assertEqual(request("GET", "/", {"Host": f"evil.example:{port}"})[0], 421)
                self.assertEqual(request("POST", "/refresh", {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})[0], 403)
                self.assertEqual(request("POST", "/refresh", {"Sec-Fetch-Site": "cross-site"})[0], 403)
                self.assertEqual(request("GET", "/?refresh=1")[0], 200)
                self.assertEqual(request("GET", "/anything")[0], 404)
            finally:
                server.terminate()
                server.wait(timeout=30)

    def test_a_failed_build_is_shown_on_the_page(self):
        import threading, urllib.request
        from toolkit.dashboard import serve
        started = threading.Event()
        holder = {}

        def ready(server):
            holder["server"] = server
            started.set()

        def broken():
            raise RuntimeError("database is locked")
        thread = threading.Thread(target=serve, args=(broken,), kwargs=dict(port=0, max_age_minutes=0, ready=ready), daemon=True)
        thread.start()
        started.wait(10)
        try:
            page = urllib.request.urlopen(f"http://127.0.0.1:{holder['server'].server_address[1]}/", timeout=30).read().decode()
            self.assertIn("The latest rebuild failed: database is locked", page)
        finally:
            holder["server"].shutdown()


class DashboardEdges(unittest.TestCase):
    def test_one_day_and_half_given_dates(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
            base = [sys.executable, "-m", "toolkit.run", "dashboard", "--config", str(t / "demo" / "config.json"), "--out", str(t / "runs")]
            one_day = subprocess.run(base + ["--start", "2026-11-30", "--end", "2026-11-30"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(one_day.returncode, 0, one_day.stderr)
            half = subprocess.run(base + ["--start", "2026-11-03"], cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(half.returncode, 0)
            self.assertIn("both --start and --end", half.stderr)

    def test_losses_are_kept_when_the_site_grows(self):
        from toolkit import reports
        raw = [dict(level="page", key=f"/up{n}", period=period, clicks=(100 if period == "now" else 0) * 7, impressions=1000,
                    position_sum=0) for n in range(30) for period in ("now", "prev")]
        raw += [dict(level="page", key=f"/down{n}", period=period, clicks=(0 if period == "now" else 50) * 7, impressions=1000,
                     position_sum=0) for n in range(5) for period in ("now", "prev")]
        ndays = {reports.URL: {"now": 7, "prev": 7}}
        import datetime as dt
        week = lambda day: (dt.date(2026, 11, day), dt.date(2026, 11, day + 6))
        rows, _ = reports.derive_movers(raw, {}, week(8), week(1), [], ndays)
        movers = [row for row in rows if row["level"] == "page"]
        self.assertEqual(sum(row["clicks_change_per_day"] < 0 for row in movers), 5)
        self.assertEqual(sum(row["clicks_change_per_day"] > 0 for row in movers), 25)


class FindingsTitles(unittest.TestCase):
    def test_titles_give_the_comparison_dates(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
            out = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "traffic_change", "--start", "2026-11-03", "--end", "2026-11-30",
                                  "--config", str(t / "demo" / "config.json"), "--out", str(t / "runs")],
                                 cwd=ROOT, capture_output=True, text=True, check=True).stdout
            self.assertIn("against the previous period 2026-10-06..2026-11-02", out)
