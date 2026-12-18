"""docs/tutorial.md and docs/quick-start.md quote real output from the demo data. Each quoted line must still be what
the toolkit prints, so the docs cannot drift from the code."""
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class DocsMatchOutput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
        base = ["--config", str(t / "demo" / "config.json"), "--out", str(t / "runs")]
        go = lambda *a: subprocess.run([sys.executable, "-m", "toolkit.run", *a, *base], cwd=ROOT, capture_output=True,
                                       text=True, check=True).stdout
        cls.out = "\n".join([
            go("run", "overview", "--start", "2026-11-03", "--end", "2026-11-30"),
            go("ask", "traffic_change", "--start", "2026-11-03", "--end", "2026-11-30"),
            go("run", "outlier_drivers", "--day", "2026-10-20", "--start", "2026-10-06", "--end", "2026-11-02"),
            go("ask", "diagnose", "--start", "2026-11-10", "--end", "2026-11-30"),
            go("ask", "update_impact", "--start", "2026-10-01", "--end", "2026-11-30"),
            go("record", "--start", "2026-10-01", "--end", "2026-10-31", "--label", "October 2026"),
            go("check")])
        cls.flat = " ".join(cls.out.split())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def quoted(self, page):
        """Every line inside a fenced output block that is not a command, split at '...' into checkable pieces."""
        lines, inside, cmd = [], False, False
        for l in (ROOT / "docs" / page).read_text().splitlines():
            if l.startswith("```"):
                inside = not inside; cmd = False; continue
            if not inside: continue
            if l.startswith(("python3 ", "git ", "cd ", "  --", "./", "cp ", "source ", "python ")) or cmd:
                cmd = l.rstrip().endswith("\\"); continue
            lines += [p.strip() for p in l.split("...") if len(p.strip()) > 6]
        return lines

    def test_tutorial_quotes_are_real_output(self):
        for piece in self.quoted("tutorial.md"):
            with self.subTest(piece=piece):
                self.assertIn(" ".join(piece.split()), self.flat)

    def test_quick_start_quote_is_real_output(self):
        for piece in self.quoted("quick-start.md"):
            with self.subTest(piece=piece):
                self.assertIn(" ".join(piece.split()), self.flat)


class QuestionsPage(unittest.TestCase):
    """docs/questions.md answers each question from the companion article with a playbook, report or SQL file:
    every one it names must exist (ROADMAP S21)."""
    def test_every_named_playbook_report_and_file_exists(self):
        sys.path.insert(0, str(ROOT))
        from toolkit.playbooks import PLAYBOOKS
        from toolkit.reports import REPORTS
        import re
        text = (ROOT / "docs" / "questions.md").read_text()
        asks = re.findall(r"`ask (\w+)", text); runs = re.findall(r"`run (\w+)", text)
        files = re.findall(r"`((?:queries|GSC-setup)/[\w/.-]+)`", text)
        self.assertGreater(len(asks) + len(runs) + len(files), 15)
        for p in asks: self.assertIn(p, PLAYBOOKS)
        for r in runs: self.assertIn(r, REPORTS)
        for f in files: self.assertTrue((ROOT / f).exists(), f)
        self.assertIn("event add", text); self.assertIn("`impact`", text)


class InstallPrompt(unittest.TestCase):
    def test_the_prompt_library_carries_the_readme_install_prompt(self):
        import re
        readme = (ROOT / "README.md").read_text()
        prompt = re.search(r"Open the agent in the folder you want the toolkit in and paste this:\n\n```\n(.*?)```", readme, re.S).group(1)
        self.assertIn("dashboard --serve", prompt)
        self.assertIn(prompt, (ROOT / "docs" / "prompts.md").read_text())
