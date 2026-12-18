"""A local MCP server for the Web Data Toolkit, standard library only (JSON-RPC over stdio).

  python3 /path/to/web-data-toolkit/toolkit/mcp_server.py --config /path/to/config.json

Claude Code:
  claude mcp add web-data-toolkit -- python3 /path/to/toolkit/mcp_server.py --config /path/to/config.json
Desktop apps:
  {"mcpServers": {"web-data-toolkit": {"command": "python3",
    "args": ["/path/to/toolkit/mcp_server.py", "--config", "/path/to/config.json"]}}}

Every tool runs the toolkit's own command line, python3 -m toolkit.run ... --json. So the checks, the refusals and
the error hints are the same as for an agent that runs commands. The tools read your data and write only run output:
the run folders, report.html and PACK.md. Nothing here records periods, edits the config or sends data anywhere. The
data stays where the config points: the local database, or BigQuery through your own `bq` sign-in."""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROTOCOL = "2025-06-18"
SUPPORTED = ("2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = ("Search Console analysis with fixed, tested reports. For a question, call list_playbooks and ask the "
                "playbook that matches; use run_report for narrower questions. Report the findings in order with the "
                "numbers exactly as written: do not compute new percentages, shares or differences, give figures with "
                "and without outlier days when both are given, put the limits next to the headline, and treat a Google "
                "update in the window as timing, not cause. Dates are YYYY-MM-DD.")
DATES = {"start": {"type": "string", "description": "first day, YYYY-MM-DD"},
         "end": {"type": "string", "description": "last day, YYYY-MM-DD"},
         "compare": {"type": "string", "enum": ["previous", "yoy"], "description": "previous period (default) or the same weekdays last year"}}
TOOLS = [
    {"name": "list_playbooks", "description": "The analysis playbooks and the questions each one answers.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "list_reports", "description": "The named reports and what each one gives.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "ask", "description": "Run a playbook. Returns numbered findings with their sources, then the limits.",
     "inputSchema": {"type": "object", "required": ["playbook", "start", "end"],
                     "properties": {"playbook": {"type": "string"}, **DATES}}},
    {"name": "run_report", "description": "Run one named report. Returns its label, notes and rows (up to 200).",
     "inputSchema": {"type": "object", "required": ["report", "start", "end"],
                     "properties": {"report": {"type": "string"}, **DATES,
                                    "day": {"type": "string", "description": "outlier_drivers: the day, YYYY-MM-DD"},
                                    "segment": {"type": "string", "description": "segment_drill: the segment"}}}},
    {"name": "get_sql", "description": "The SQL a report runs, and the days-with-data query to divide by.",
     "inputSchema": {"type": "object", "required": ["report", "start", "end"],
                     "properties": {"report": {"type": "string"}, **DATES}}},
    {"name": "check", "description": "Re-run the recorded known periods. Any change means the data moved: stop and say so.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "render", "description": "Make report.html (charts and tables) from a run folder. Returns its path.",
     "inputSchema": {"type": "object", "required": ["folder"], "properties": {"folder": {"type": "string"}}}},
    {"name": "dashboard", "description": "Make dashboard.html: stat tiles, the main chart, drivers, gains and losses, top pages and queries. "
                                         "Without dates, the latest 28 days against the 28 before. Returns its path.",
     "inputSchema": {"type": "object", "properties": {**DATES}}},
    {"name": "pack", "description": "Write PACK.md (results, rules, glossary) from a run folder. Returns its path. The user decides where it goes.",
     "inputSchema": {"type": "object", "required": ["folder"],
                     "properties": {"folder": {"type": "string"}, "redact_queries": {"type": "boolean"}}}},
]


class ToolError(Exception):
    pass


def cli(cfg, *args, json_out=True):
    command = [sys.executable, "-m", "toolkit.run", *args, "--config", cfg] + (["--json"] if json_out else [])
    process = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if process.returncode:
        message = ((process.stderr or process.stdout).strip().splitlines() or ["failed"])[-1].removeprefix("toolkit.run: error: ")
        message = re.sub(r"use `run (\w+)`", r"use the run_report tool with report \1", message)
        raise ToolError(re.sub(r"use `ask (\w+)`", r"use the ask tool with playbook \1", message))
    return process.stdout


def _plain(a):
    """Every argument value is a plain value, never an option. The command line would read a value that starts with
    '-' as an option."""
    for name, value in a.items():
        if isinstance(value, str) and value.startswith("-"):
            raise ToolError(f"{name}: a value cannot start with '-'")


def _dates(a):
    out = ["--start", str(a.get("start", "")), "--end", str(a.get("end", ""))]
    if a.get("compare"):
        out += ["--compare", a["compare"]]
    return out


def call(cfg, name, a):
    _plain(a)
    if name == "list_playbooks":
        return cli(cfg, "playbooks", json_out=False)
    if name == "list_reports":
        return cli(cfg, "list", json_out=False)
    if name == "ask":
        result = json.loads(cli(cfg, "ask", str(a.get("playbook", "")), *_dates(a)).strip().splitlines()[-1])
        lines = [result["title"], ""] + [f"{number}. {text} (source: {source})"
                                         for number, (text, source) in enumerate(result["findings"], 1)]
        return "\n".join(lines + ["", "Limits:"] + [f"- {limit}" for limit in result["limits"]] + ["", f"Saved: {result['saved']}"])
    if name == "run_report":
        extra = [part for option in ("day", "segment") if a.get(option) for part in (f"--{option}", a[option])]
        result = json.loads(cli(cfg, "run", str(a.get("report", "")), *_dates(a), *extra).strip().splitlines()[-1])
        return json.dumps({"label": result["label"], "notes": result["notes"], "rows": result["rows"][:200],
                           "rows_total": len(result["rows"]), "saved": result["saved"]}, default=str)
    if name == "get_sql":
        return cli(cfg, "sql", str(a.get("report", "")), *_dates(a), json_out=False)
    if name == "check":
        return cli(cfg, "check", json_out=False)
    if name == "dashboard":
        if bool(a.get("start")) != bool(a.get("end")):
            raise ToolError("give both start and end, or neither for the latest 28 days")
        dates = _dates(a) if a.get("start") else (["--compare", a["compare"]] if a.get("compare") else [])
        return cli(cfg, "dashboard", *dates, json_out=False).strip().splitlines()[-1]
    if name in ("render", "pack"):
        args = [name, str(a.get("folder", ""))] + (["--redact-queries"] if name == "pack" and a.get("redact_queries") else [])
        return cli(cfg, *args, json_out=False).strip().splitlines()[-1]
    raise ToolError(f"unknown tool {name!r}")


def handle(cfg, msg):
    """One JSON-RPC message to a response dict, or None for a notification."""
    # MCP sends single objects. A batch, a number or a string is an invalid request.
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request: send one JSON object"}}
    message_id, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    # A message with no method is a response from the client. The server never answers it.
    if method is None:
        return None
    # A message with no id is a notification, for example notifications/initialized.
    if message_id is None:
        return None
    if not isinstance(params, dict) or not isinstance(params.get("arguments", {}) or {}, dict):
        return {"jsonrpc": "2.0", "id": message_id, "error": {"code": -32602, "message": "invalid params: params and arguments are objects"}}
    if method == "initialize":
        requested_version = params.get("protocolVersion")
        result = {"protocolVersion": requested_version if requested_version in SUPPORTED else PROTOCOL, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "web-data-toolkit", "version": "1.2"}, "instructions": INSTRUCTIONS}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            result = {"content": [{"type": "text", "text": call(cfg, params.get("name"), params.get("arguments") or {})}]}
        except ToolError as error:
            result = {"content": [{"type": "text", "text": str(error)}], "isError": True}
        # The server must outlive any one bad call.
        except Exception as error:
            result = {"content": [{"type": "text", "text": f"the tool failed: {type(error).__name__}: {error}"}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": message_id, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def main():
    parser = argparse.ArgumentParser(description="Web Data Toolkit MCP server (stdio)")
    parser.add_argument("--config", default=os.path.join(ROOT, "toolkit", "config.json"))
    cfg = os.path.abspath(parser.parse_args().config)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            response = handle(cfg, message)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
