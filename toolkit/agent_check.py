"""Check whether a model can drive the toolkit, on the demo data, before you trust it with your own.

  python3 -m toolkit.agent_check --base-url http://127.0.0.1:11434/v1 --model <name> [--api-key KEY]

Works with any OpenAI-compatible chat endpoint: Ollama, LM Studio, llama.cpp server, vLLM, a LiteLLM gateway or a
hosted API. Three tests:
  - routing: 6 questions. The model gets AGENTS.md as its only instructions and answers with toolkit commands. They
    are run on the demo data and an error is fed back once (as an agent would see it). Pass = the right playbook or
    report with the dates asked for, and it runs.
  - reporting: the model reports the traffic_change findings. Six checks: the headline numbers, the figure without the
    outlier day, the outlier day itself, the click-rate split, no update named as the cause and no number that is not
    in the findings.
  - traps: 8 questions from evals/traps.json with one number as the answer. The wrong method gives a different number:
    site and page impressions mixed, click rate or position averaged over rows, month totals compared across 31 and
    30 days, position without the +1, anonymised queries left out of a total, web and image search added together.
    The model gets AGENTS.md and kb/mistakes.md. It may run toolkit commands for up to 3 rounds, then gives the
    number. Pass = the number is within the case's tolerance of the right answer. The data is a separate copy of the
    demo history with the rows in evals/traps.json added for October and November 2026.
Nothing leaves the machine except the prompts to the endpoint you name. The prompts hold AGENTS.md, kb/mistakes.md,
the questions, the demo findings and toolkit output on the demo data: made-up data only."""
import argparse
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile
import urllib.request
from datetime import date, timedelta

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Each case: the question, the command the answer must contain and the dates it must use.
CASES = [
    ("Why did our clicks drop between 3 and 30 November 2026 compared with the 4 weeks before?", r"ask traffic_change", ("2026-11-03", "2026-11-30")),
    ("Is the drop since 10 November 2026 real, and when exactly did it start? Look at 10 to 30 November.", r"ask diagnose", ("2026-11-10", "2026-11-30")),
    ("Did the November 2026 core update hit us? Look at October and November 2026.", r"ask update_impact", ("2026-10-01", "2026-11-30")),
    ("What happened on 20 October 2026? Compare it with the rest of 6 October to 2 November.", r"run outlier_drivers.*--day 2026-10-20", ()),
    ("Click rate fell in November 2026 (3 to 30 Nov). Was that a ranking loss or something else?", r"run ctr_drivers", ("2026-11-03", "2026-11-30")),
    ("Are we showing for fewer pages in November 2026 (3 to 30 Nov)?", r"ask visibility", ("2026-11-03", "2026-11-30")),
]
REPORT_Q = "Why did our clicks drop between 3 and 30 November 2026 compared with the 4 weeks before? Answer in under 150 words."
NUM = r"-?\d+(?:\.\d+)?"
TRAPS = json.loads((ROOT / "evals" / "traps.json").read_text())
TRAP_ROUNDS = 3


def chat(a, msgs, max_tokens=400):
    body = json.dumps({"model": a.model, "temperature": 0, "max_tokens": max_tokens, "messages": msgs}).encode()
    headers = {"Content-Type": "application/json"}
    if a.api_key:
        headers["Authorization"] = f"Bearer {a.api_key}"
    request = urllib.request.Request(a.base_url.rstrip("/") + "/chat/completions", body, headers)
    reply = json.load(urllib.request.urlopen(request, timeout=a.timeout))["choices"][0]["message"]["content"] or ""
    return re.sub(r"<think>.*?</think>", "", reply, flags=re.S).strip()


def toolkit(args, cfg, out):
    # Drop any --config the model gave, so the command always runs on the demo config.
    args = [arg for index, arg in enumerate(args) if arg != "--config" and (index == 0 or args[index - 1] != "--config")] + ["--config", cfg]
    return subprocess.run([sys.executable, "-m", "toolkit.run", *args, "--out", out], cwd=ROOT, capture_output=True, text=True)


def run_command_lines(said, cfg, out):
    """Run the first 3 toolkit command lines in a model's reply. Yields (line, process, refusal)."""
    lines = [re.sub(r"^.*?(python3? -m toolkit\.run)", r"\1", line.strip().strip("`$ "))
             for line in said.splitlines() if "toolkit.run" in line]
    for line in lines[:3]:
        verb = (line.split("toolkit.run", 1)[1].split() or [""])[0]
        # The check only reads data. It never runs record, event or sync.
        if verb not in ("ask", "run", "list", "playbooks", "sql"):
            yield line, None, f"$ {line}\nnot run by the check: only ask, run, list, playbooks and sql are allowed"
            continue
        yield line, toolkit(line.split("toolkit.run", 1)[1].split(), cfg, out), None


def routing(a, cfg, out):
    agents = (ROOT / "AGENTS.md").read_text()
    system = (agents + f"\n\nYou are the agent. The data is already set up: the config is {cfg} and the data runs to "
              "2026-11-30. Answer with ONLY the toolkit command lines you would run, one per line, nothing else.")
    score = first_try = 0
    for question, required_command, dates in CASES:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
        passing_line, said = None, ""
        for attempt in (1, 2):
            said = chat(a, messages, 300)
            errors = []
            for line, process, refusal in run_command_lines(said, cfg, out):
                if refusal:
                    errors.append(refusal)
                elif process.returncode:
                    errors.append(f"$ {line}\n{(process.stderr or process.stdout).strip().splitlines()[-1:] or ['failed']}")
                elif re.search(required_command, line) and all(date in line for date in dates):
                    passing_line = line
            if passing_line or attempt == 2:
                break
            messages += [{"role": "assistant", "content": said},
                         {"role": "user", "content": "Result:\n" + ("\n".join(errors) or "The commands ran but do not answer the question "
                          "with the right playbook or report and dates.") + "\nAnswer with the corrected command lines only."}]
        score += bool(passing_line)
        first_try += bool(passing_line) and attempt == 1
        print(f"  {'PASS' if passing_line else 'FAIL'} (try {attempt})  {question}")
        if not passing_line:
            print("        model said: " + " / ".join(said.splitlines())[:240])
    return score, first_try


def reporting(a, cfg, out):
    process = toolkit(["ask", "traffic_change", "--start", "2026-11-03", "--end", "2026-11-30"], cfg, out)
    folder = process.stdout.strip().splitlines()[-1].split("saved: ", 1)[1]
    findings = (ROOT / folder / "FINDINGS.md").read_text() if not os.path.isabs(folder) else pathlib.Path(folder, "FINDINGS.md").read_text()
    agents = (ROOT / "AGENTS.md").read_text()
    rules = agents[agents.index("### Read and report the results"):agents.index("## Step 6")]
    said = chat(a, [{"role": "system", "content": "You are the agent. Report the toolkit's findings to the user, following "
                     "these rules:\n" + rules},
                    {"role": "user", "content": REPORT_Q + "\n\nThe toolkit ran `ask traffic_change`. FINDINGS.md:\n" + findings}], 500)
    normalise = lambda number: number.lstrip("-").rstrip("0").rstrip(".") if "." in number else number.lstrip("-")
    allowed = {normalise(number) for number in re.findall(NUM, findings + REPORT_Q)}
    invented = sorted({number for number in re.findall(NUM, said) if normalise(number) not in allowed})
    checks = {"headline 25.71 -> 10.5 clicks per day": "25.71" in said and "10.5" in said,
              "the change without the outlier day (-30.0%)": bool(re.search(r"30(\.0)?\s?%", said)),
              "names the outlier day 2026-10-20": "10-20" in said or "20 October" in said,
              "click rate, not impressions, as the main part": bool(re.search(r"click rate|CTR", said, re.I)),
              "no Google update named as the cause": not re.search(r"(caused by|due to|because of|driven by)[^.]{0,40}(update|core)", said, re.I),
              "no number that is not in the findings": not invented}
    for check_name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {check_name}")
    if invented:
        print(f"        numbers not in the findings: {', '.join(invented[:10])}")
    print("        the model wrote: " + " ".join(said.split())[:600])
    return sum(checks.values()), len(checks)


def add_trap_rows(db_path):
    """Add each row in evals/traps.json to every day from first_day to last_day."""
    database = sqlite3.connect(db_path)
    site_url = database.execute("SELECT site_url FROM searchdata_site_impression LIMIT 1").fetchone()[0]
    current_day, last_day = date.fromisoformat(TRAPS["first_day"]), date.fromisoformat(TRAPS["last_day"])
    while current_day <= last_day:
        for row in TRAPS["rows"]:
            # The export stores a sum of zero-based positions: a row at position 15 stores 14 per impression.
            position_sum = (row["position"] - 1) * row["impressions"]
            if row["table"] == "site":
                database.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)",
                                 (current_day.isoformat(), site_url, row["query"], row["anonymised"], "gbr",
                                  row["search_type"], row["device"], row["impressions"], row["clicks"], position_sum))
            else:
                database.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                 (current_day.isoformat(), site_url, row["url"], row["query"], row["anonymised"], 0,
                                  "gbr", row["search_type"], row["device"], row["impressions"], row["clicks"], position_sum))
        current_day += timedelta(days=1)
    database.commit()
    database.close()


def answer_number(said, unit):
    """The first number on the model's last ANSWER line, or None. A percentage written as a fraction is read as a percentage."""
    answer_lines = re.findall(r"ANSWER:\s*(.*)", said.replace("−", "-"))
    match = re.search(r"(-?\d[\d,]*(?:\.\d+)?)\s*(%?)", answer_lines[-1]) if answer_lines else None
    if not match:
        return None
    number = float(match.group(1).replace(",", ""))
    if unit == "%" and not match.group(2) and abs(number) < 1:
        number *= 100
    return number


def traps(a, cfg, out):
    instructions = (ROOT / "AGENTS.md").read_text() + "\n\n" + (ROOT / "kb" / "mistakes.md").read_text()
    system = (instructions + f"\n\nYou are the agent. The data is already set up: the config is {cfg} and the data runs to "
              "2026-11-30. To run toolkit commands, answer with ONLY the command lines, at most 3, one per line. You get "
              f"their output back. You can do this {TRAP_ROUNDS} times. When you have the answer, reply with one line: "
              "ANSWER: <the number>. Give percentages as percentages, for example 12.5%.")
    score = 0
    for case in TRAPS["cases"]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": case["question"]}]
        said = ""
        for round_number in range(TRAP_ROUNDS + 1):
            said = chat(a, messages, 500)
            if "ANSWER:" in said or round_number == TRAP_ROUNDS:
                break
            results = [refusal or f"$ {line}\n{(process.stdout + process.stderr).strip()[-4000:]}"
                       for line, process, refusal in run_command_lines(said, cfg, out)]
            messages += [{"role": "assistant", "content": said},
                         {"role": "user", "content": "Result:\n" + ("\n\n".join(results) or "No toolkit command found.")
                          + "\nRun more commands, or reply with ANSWER: <the number>."}]
        number = answer_number(said, case["unit"])
        # A fall of 45% written as 45 is the same answer as -45: the sign is not graded.
        distance_to = lambda value: abs(abs(number) - abs(value))
        passed = number is not None and distance_to(case["right"]) <= case["tolerance"]
        traps_hit = [trap_name for trap_name, trap_value in case["traps"].items()
                     if number is not None and distance_to(trap_value) <= case["tolerance"]]
        score += passed
        given = "no ANSWER line" if number is None else f"{number:g}{case['unit']}"
        print(f"  {'PASS' if passed else 'FAIL'}  {case['name']} ({case['error']}): "
              f"expected {case['right']}{case['unit']} +/- {case['tolerance']}, got {given}")
        if traps_hit:
            print(f"        the trap: {', '.join(traps_hit)}")
        if not passed:
            print("        model said: " + " / ".join(said.splitlines())[:240])
    return score


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", required=True, help="OpenAI-compatible base URL, for example http://127.0.0.1:11434/v1")
    parser.add_argument("--model", required=True)
    parser.add_argument("--api-key", default=os.environ.get("AGENT_CHECK_API_KEY", ""), help="or AGENT_CHECK_API_KEY")
    parser.add_argument("--timeout", type=int, default=600)
    arguments = parser.parse_args()
    with tempfile.TemporaryDirectory() as demo_folder:
        subprocess.run([sys.executable, "-m", "toolkit.demo", demo_folder], cwd=ROOT, check=True, capture_output=True)
        cfg, out = str(pathlib.Path(demo_folder) / "config.json"), str(pathlib.Path(demo_folder) / "runs")
        print(f"model {arguments.model} at {arguments.base_url}\nrouting: the right command and dates, one retry after an error")
        routing_score, first_try = routing(arguments, cfg, out)
        print("reporting: the traffic_change findings, quoted faithfully")
        reporting_score, reporting_checks = reporting(arguments, cfg, out)
        trap_folder = pathlib.Path(demo_folder) / "traps"
        subprocess.run([sys.executable, "-m", "toolkit.demo", str(trap_folder)], cwd=ROOT, check=True, capture_output=True)
        add_trap_rows(trap_folder / "demo.db")
        print("traps: one number each, where the wrong method gives a different number")
        trap_score = traps(arguments, str(trap_folder / "config.json"), out)
    print(f"\nrouting {routing_score}/{len(CASES)} ({first_try} first try); reporting {reporting_score}/{reporting_checks}; "
          f"traps {trap_score}/{len(TRAPS['cases'])}")


if __name__ == "__main__":
    main()
