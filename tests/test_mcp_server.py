"""The MCP server over stdio, as a client sees it: initialize, list the tools, run a playbook on the demo data, and a
wrong call returns a tool error that names the right tool."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class MCPServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                                              "clientInfo": {"name": "test", "version": "0"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ask", "arguments":
                    {"playbook": "diagnose", "start": "2026-11-10", "end": "2026-11-30"}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "ask", "arguments":
                    {"playbook": "ctr_drivers", "start": "2026-11-03", "end": "2026-11-30"}}},
                {"jsonrpc": "2.0", "id": 5, "method": "nope"},
                {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "dashboard", "arguments": {}}}]
        p = subprocess.run([sys.executable, str(ROOT / "toolkit" / "mcp_server.py"), "--config", str(t / "demo" / "config.json")],
                           input="\n".join(json.dumps(m) for m in msgs) + "\n", capture_output=True, text=True, cwd=t, timeout=300)
        cls.out = {m["id"]: m for m in map(json.loads, p.stdout.splitlines())}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_one_response_per_request_and_none_for_the_notification(self):
        self.assertEqual(sorted(self.out), [1, 2, 3, 4, 5, 6])

    def test_initialize_states_the_reporting_rules(self):
        r = self.out[1]["result"]
        self.assertEqual(r["serverInfo"]["name"], "web-data-toolkit"); self.assertIn("timing, not cause", r["instructions"])

    def test_tools_are_read_only(self):
        names = {t["name"] for t in self.out[2]["result"]["tools"]}
        self.assertEqual(names, {"list_playbooks", "list_reports", "ask", "run_report", "get_sql", "check", "render", "dashboard", "pack"})

    def test_dashboard_without_dates_shows_the_latest_data(self):
        path = pathlib.Path(self.out[6]["result"]["content"][0]["text"])
        self.assertEqual(path.name, "dashboard.html")
        self.assertIn("2026-11-03 to 2026-11-30", path.read_text())

    def test_ask_returns_the_findings(self):
        text = self.out[3]["result"]["content"][0]["text"]
        self.assertIn("The strongest step is on 2026-11-10", text); self.assertIn("Limits:", text)

    def test_a_report_name_given_to_ask_names_the_right_tool(self):
        r = self.out[4]["result"]
        self.assertTrue(r["isError"]); self.assertIn("use the run_report tool with report ctr_drivers", r["content"][0]["text"])

    def test_unknown_method_is_a_jsonrpc_error(self):
        self.assertEqual(self.out[5]["error"]["code"], -32601)


class MCPServerSurvivesBadInput(unittest.TestCase):
    """BUG-1221: each of these ended the server process; now each gets an error and the next call still works."""
    def test_bad_input_gets_errors_and_the_server_keeps_answering(self):
        with tempfile.TemporaryDirectory() as t:
            subprocess.run([sys.executable, "-m", "toolkit.demo", t], cwd=ROOT, check=True, capture_output=True)
            call = lambda i, args: json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": "run_report", "arguments": args}})
            lines = ["[1, 2]", "5", "{not json",
                     json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": [1]}),
                     json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "ask", "arguments": [1]}}),
                     call(12, {"report": "-h", "start": "2026-11-03", "end": "2026-11-30"}),
                     call(13, {"report": "overview", "start": "--out=/tmp/x", "end": "2026-11-30"}),
                     json.dumps({"jsonrpc": "2.0", "id": 99, "result": {}}),          # a response from the client: no reply
                     call(14, {"report": "overview", "start": "2026-11-03", "end": "2026-11-30"})]
            p = subprocess.run([sys.executable, str(ROOT / "toolkit" / "mcp_server.py"), "--config", str(pathlib.Path(t) / "config.json")],
                               input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 0, p.stderr[-800:])
            out = [json.loads(l) for l in p.stdout.splitlines()]
            by_id = {m.get("id"): m for m in out}
            self.assertEqual(len([m for m in out if m.get("id") is None]), 3)          # array, number, bad JSON
            for i in (10, 11): self.assertEqual(by_id[i]["error"]["code"], -32602)
            for i in (12, 13): self.assertTrue(by_id[i]["result"]["isError"])
            self.assertNotIn(99, by_id)
            self.assertIn("cross-check", by_id[14]["result"]["content"][0]["text"])
