"""pack: one Markdown file with the findings, results, rules and glossary; --redact-queries removes query text but
never touches URLs and leaves the SQL out."""
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Pack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
        # BUG-1220: a query shaped like a URL, and a brand variant that brand_helper reports as a word
        import sqlite3
        db = sqlite3.connect(t / "demo" / "demo.db"); site = "sc-domain:example.com"
        import datetime as dt
        for i in range(42):                                              # both periods alike: the demo's story is unchanged
            day = (dt.date(2026, 10, 20) + dt.timedelta(days=i)).isoformat()
            db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,0,0,'gbr','WEB','DESKTOP',30,3,90.0)",
                       (day, site, "https://example.com/a", "https://acme.com/login secret"))
            db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,0,'gbr','WEB','DESKTOP',40,6,120.0)", (day, site, "acmeshoes discount"))
            db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,0,0,'gbr','WEB','DESKTOP',20,2,60.0)",
                       (day, site, "https://example.com/a", "https://example.com/a"))   # a query equal to a page URL
        db.commit(); db.close()
        go = lambda *a: subprocess.run([sys.executable, "-m", "toolkit.run", *a, "--config", str(t / "demo" / "config.json")],
                                       cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
        folder = json.loads(go("ask", "diagnose", "--start", "2026-11-10", "--end", "2026-11-30", "--out", str(t / "runs"), "--json"))["saved"]
        go("run", "brand_helper", "--start", "2026-11-10", "--end", "2026-11-30", "--out", folder)
        cls.plain = pathlib.Path(go("pack", folder)).read_text()
        cls.red = pathlib.Path(go("pack", folder, "--redact-queries")).read_text()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pack_holds_findings_results_rules_and_glossary(self):
        for s in ("## Findings", "Level 4 - when? The strongest step is on 2026-11-10", "## Limits", "### contribution",
                  "## Rules for reporting these results", "timing, not cause", "## Glossary", "```sql",
                  "do not compute new percentages"):
            self.assertIn(s, self.plain)

    def test_redaction_removes_query_text_but_keeps_urls(self):
        text_outside_urls = re.sub(r"https?://\S+", "", self.red)
        self.assertIn("acme.com/login", self.plain); self.assertIn("acmeshoes", self.plain)   # present before redaction
        self.assertNotIn("acme.com/login", self.red)                     # BUG-1220: a URL-shaped query is a query
        self.assertNotIn("acmeshoes", self.red)                          # BUG-1220: brand_helper's words come from queries
        for q in ("spike", "acme shoes", "red shoes"):
            self.assertNotRegex(text_outside_urls, r"(?<![\w-])" + re.escape(q) + r"(?![\w-])")
        for page in ("| https://example.com/a |", "| https://example.com/spike |"):
            self.assertIn(page, self.red)                                # page cells stay byte-identical (BUG-1220 re-check)
        self.assertNotRegex(self.red, r"query-\d{3}/")                  # a label followed by a path = a rewritten URL
        self.assertIn("https://example.com/spike", self.red)       # a page URL that contains a query word stays whole
        self.assertIn("queries query-001 -14.29; query-002 -6", self.red)
        self.assertNotIn("```sql", self.red)


class QuotedURLQuery(unittest.TestCase):
    def test_a_url_shaped_query_in_quotes_or_brackets_is_redacted(self):
        # BUG-1220 re-check edge case: a finding that quotes or brackets a URL-shaped query key
        import csv
        from toolkit.pack import pack
        with tempfile.TemporaryDirectory() as t:
            run = pathlib.Path(t) / "x_segment_drill"; run.mkdir()
            (run / "manifest.json").write_text(json.dumps({"report": "segment_drill", "label": "l", "notes": []}))
            with open(run / "result.csv", "w", newline="") as f:
                w = csv.DictWriter(f, ["level", "key"]); w.writeheader()
                w.writerow({"level": "query", "key": "https://acme.com/login secret"}); w.writerow({"level": "page", "key": "https://acme.com/login"})
            (pathlib.Path(t) / "findings.json").write_text(json.dumps({"title": "t", "limits": [], "findings": [
                {"text": "queries 'https://acme.com/login secret': -3; (https://acme.com/login secret) +1; \"https://acme.com/login secret\"", "source": "s"}]}))
            out = pathlib.Path(pack(t, redact=True)).read_text()
            self.assertNotIn("secret", out)
            self.assertIn("| page | https://acme.com/login |", out)
