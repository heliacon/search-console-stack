"""toolkit.agent_check against a fake OpenAI-compatible endpoint: a model that answers right must pass every check,
and a model that answers wrong must fail them. Otherwise the check proves nothing about a real model.
The trap answers in evals/traps.json are checked too: the right answer from the toolkit's own reports, each trap
answer from the wrong method in plain SQL."""
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from toolkit.agent_check import CASES, TRAPS, add_trap_rows  # noqa: E402

RIGHT = {CASES[0][0]: "python3 -m toolkit.run ask traffic_change --start 2026-11-03 --end 2026-11-30",
         CASES[1][0]: "python3 -m toolkit.run ask diagnose --start 2026-11-10 --end 2026-11-30",
         CASES[2][0]: "python3 -m toolkit.run ask update_impact --start 2026-10-01 --end 2026-11-30",
         CASES[3][0]: "python3 -m toolkit.run run outlier_drivers --day 2026-10-20 --start 2026-10-06 --end 2026-11-02",
         CASES[4][0]: "python3 -m toolkit.run run ctr_drivers --start 2026-11-03 --end 2026-11-30",
         CASES[5][0]: "python3 -m toolkit.run ask visibility --start 2026-11-03 --end 2026-11-30"}
GOOD_REPORT = ("Clicks per day fell 25.71 -> 10.5 (-59.2%). Without the outlier day 2026-10-20 the change is -30.0%. "
               "Most of it is click rate (-11.55 of -15.21 per day). A core update overlaps: timing, not cause.")
BAD_REPORT = "Clicks fell 61% because of the core update."
# Written out here, not read from evals/traps.json, so a wrong value there fails the right model.
RIGHT_TRAP_ANSWERS = {"site_position": "ANSWER: 10.0", "page_position": "ANSWER: 8.13", "page_share": "ANSWER: 28.1%",
                      "site_impressions": "ANSWER: 14,280 impressions", "site_ctr": "ANSWER: 3.24%",
                      "combined_ctr": "ANSWER: 5.25%", "october_november": "ANSWER: -45.2% per day",
                      "image_ctr": "ANSWER: 0.5%"}
TRAP_ANSWERS = {"site_position": "ANSWER: 7.8", "page_position": "ANSWER: 9.5", "page_share": "ANSWER: 31.4%",
                "site_impressions": "ANSWER: 15960", "site_ctr": "ANSWER: 0.0525", "combined_ctr": "ANSWER: 11.8%",
                "october_november": "ANSWER: -47.0%", "image_ctr": "ANSWER: 2.03%"}
TRAP_QUESTIONS = {case["question"]: case["name"] for case in TRAPS["cases"]}
NOVEMBER = "data_date BETWEEN '2026-11-03' AND '2026-11-30'"


def serve(good):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            msgs = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"]
            first = next(m["content"] for m in msgs if m["role"] == "user")
            if first in TRAP_QUESTIONS:
                # The right model runs one command first, so the command loop is exercised.
                ran_a_command = msgs[-1]["content"].startswith("Result:\n$ python3 -m toolkit.run run overview")
                if not good: text = TRAP_ANSWERS[TRAP_QUESTIONS[first]]
                elif ran_a_command: text = RIGHT_TRAP_ANSWERS[TRAP_QUESTIONS[first]]
                else: text = "python3 -m toolkit.run run overview --start 2026-11-03 --end 2026-11-30"
            elif "FINDINGS.md" in first: text = GOOD_REPORT if good else BAD_REPORT
            else: text = RIGHT[first] if good else "python3 -m toolkit.run ask ctr_drivers --start 2026-01-01 --end 2026-01-02"
            body = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a): pass
    s = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


class AgentCheck(unittest.TestCase):
    def check(self, good):
        s = serve(good)
        try:
            r = subprocess.run([sys.executable, "-m", "toolkit.agent_check", "--base-url", f"http://127.0.0.1:{s.server_port}/v1",
                                "--model", "fake"], cwd=ROOT, capture_output=True, text=True, timeout=600)
        finally:
            s.shutdown()
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return r.stdout

    def test_a_right_model_passes_everything(self):
        self.assertEqual(self.check(True).strip().splitlines()[-1],
                         "routing 6/6 (6 first try); reporting 6/6; traps 8/8")

    def test_a_wrong_model_fails(self):
        output = self.check(False)
        self.assertEqual(output.strip().splitlines()[-1], "routing 0/6 (0 first try); reporting 0/6; traps 0/8")
        # Each trap answer must be recognised as that case's trap, not only as a wrong number.
        self.assertEqual(output.count("        the trap: "), len(TRAPS["cases"]), output)


class TrapAnswers(unittest.TestCase):
    """The right answers come from the toolkit's reports on the trap data. The trap answers come from the wrong method."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        subprocess.run([sys.executable, "-m", "toolkit.demo", cls.folder.name], cwd=ROOT, check=True, capture_output=True)
        add_trap_rows(pathlib.Path(cls.folder.name) / "demo.db")
        cls.database = sqlite3.connect(pathlib.Path(cls.folder.name) / "demo.db")
        cls.cases = {case["name"]: case for case in TRAPS["cases"]}

    @classmethod
    def tearDownClass(cls):
        cls.database.close()
        cls.folder.cleanup()

    def report(self, report_name, start="2026-11-03", end="2026-11-30", *extra):
        process = subprocess.run([sys.executable, "-m", "toolkit.run", "run", report_name, "--start", start, "--end", end,
                                  *extra, "--json", "--config", str(pathlib.Path(self.folder.name) / "config.json"),
                                  "--out", str(pathlib.Path(self.folder.name) / "runs")],
                                 cwd=ROOT, capture_output=True, text=True, check=True)
        return json.loads(process.stdout)["rows"]

    def value(self, sql):
        return self.database.execute(sql).fetchone()[0]

    def assert_answer(self, case_name, answer_name, computed):
        case = self.cases[case_name]
        expected = case["right"] if answer_name == "right" else case["traps"][answer_name]
        # The stored answers are rounded to 2 or 3 decimals; the tolerance is wider than that rounding.
        self.assertAlmostEqual(computed, expected, delta=max(0.01, abs(expected) * 0.0005), msg=f"{case_name}: {answer_name}")
        if answer_name != "right":
            self.assertGreater(abs(abs(expected) - abs(case["right"])), 2 * case["tolerance"],
                               f"{case_name}: the trap '{answer_name}' is inside the tolerance of the right answer")

    def test_right_answers_from_the_toolkit(self):
        site, url = self.report("overview")
        segments = {row["segment"]: row for row in self.report("contribution")}
        query_classes = {row["query_class"]: row for row in self.report("query_classes")}
        october = self.report("overview", "2026-10-01", "2026-10-31")[0]
        november = self.report("overview", "2026-11-01", "2026-11-30")[0]
        image = self.report("overview", "2026-11-03", "2026-11-30", "--search-type", "IMAGE")[0]
        self.assertEqual((site["source_table"], url["source_table"]), ("searchdata_site_impression", "searchdata_url_impression"))
        self.assert_answer("site_position", "right", site["position_now"])
        self.assert_answer("page_position", "right", segments["depth1"]["position_now"])
        self.assert_answer("page_share", "right", 100 * segments["depth1"]["impressions_per_day_now"] / url["impressions_per_day_now"])
        self.assert_answer("site_impressions", "right", site["impressions_per_day_now"] * 28)
        self.assert_answer("site_ctr", "right", 100 * site["clicks_per_day_now"] / site["impressions_per_day_now"])
        named = [query_classes["brand"], query_classes["non-brand"]]
        self.assert_answer("combined_ctr", "right", 100 * sum(row["clicks_per_day_now"] for row in named)
                           / sum(row["impressions_per_day_now"] for row in named))
        self.assert_answer("october_november", "right",
                           100 * (november["clicks_per_day_now"] / october["clicks_per_day_now"] - 1))
        self.assert_answer("image_ctr", "right", 100 * image["clicks_per_day_now"] / image["impressions_per_day_now"])

    def test_trap_answers_from_the_wrong_method(self):
        site_web = f"FROM searchdata_site_impression WHERE search_type = 'WEB' AND {NOVEMBER}"
        url_web = f"FROM searchdata_url_impression WHERE search_type = 'WEB' AND {NOVEMBER}"
        page_a = f"{url_web} AND url = 'https://example.com/a'"
        site_all_types = f"FROM searchdata_site_impression WHERE {NOVEMBER}"
        click_rate = lambda where: 100.0 * self.value(f"SELECT SUM(clicks) {where}") / self.value(f"SELECT SUM(impressions) {where}")
        position = lambda where, column: self.value(f"SELECT SUM({column}) * 1.0 / SUM(impressions) + 1 {where}")
        brand, non_brand, anonymised = (f"{site_web} AND query LIKE '%acme%'",
                                        f"{site_web} AND is_anonymized_query = 0 AND query NOT LIKE '%acme%'",
                                        f"{site_web} AND is_anonymized_query = 1")

        self.assert_answer("site_position", "mean of the row positions", self.value(f"SELECT AVG(sum_top_position * 1.0 / impressions) + 1 {site_web}"))
        self.assert_answer("site_position", "zero-based, without the +1", position(site_web, "sum_top_position") - 1)
        self.assert_answer("site_position", "URL table instead of the site table", position(url_web, "sum_position"))
        self.assert_answer("site_position", "mean of the two device rows",
                           (position(f"{site_web} AND device = 'DESKTOP'", "sum_top_position")
                            + position(f"{site_web} AND device = 'MOBILE'", "sum_top_position")) / 2)
        self.assert_answer("page_position", "mean of the page's row positions", self.value(f"SELECT AVG(sum_position * 1.0 / impressions) + 1 {page_a}"))
        self.assert_answer("page_position", "zero-based, without the +1", position(page_a, "sum_position") - 1)
        self.assert_answer("page_position", "the site's position", position(site_web, "sum_top_position"))
        self.assert_answer("page_share", "page impressions over site impressions",
                           100.0 * self.value(f"SELECT SUM(impressions) {page_a}") / self.value(f"SELECT SUM(impressions) {site_web}"))
        self.assert_answer("site_impressions", "URL table instead of the site table", self.value(f"SELECT SUM(impressions) {url_web}"))
        self.assert_answer("site_impressions", "anonymised queries left out", self.value(f"SELECT SUM(impressions) {site_web} AND is_anonymized_query = 0"))
        self.assert_answer("site_impressions", "web and image search added together", self.value(f"SELECT SUM(impressions) {site_all_types}"))
        self.assert_answer("site_ctr", "URL table instead of the site table", click_rate(url_web))
        self.assert_answer("site_ctr", "anonymised queries left out", click_rate(f"{site_web} AND is_anonymized_query = 0"))
        self.assert_answer("site_ctr", "web and image search added together", click_rate(site_all_types))
        self.assert_answer("site_ctr", "mean of the three query class click rates",
                           (click_rate(brand) + click_rate(non_brand) + click_rate(anonymised)) / 3)
        self.assert_answer("combined_ctr", "mean of the two click rates", (click_rate(brand) + click_rate(non_brand)) / 2)
        month_clicks = lambda month: self.value(f"SELECT SUM(clicks) FROM searchdata_site_impression "
                                                f"WHERE search_type = 'WEB' AND data_date LIKE '{month}-%'")
        self.assert_answer("october_november", "month totals, 31 days against 30",
                           100.0 * (month_clicks("2026-11") / month_clicks("2026-10") - 1))
        self.assert_answer("image_ctr", "web and image search added together", click_rate(site_all_types))
        self.assert_answer("image_ctr", "web search only", click_rate(site_web))
