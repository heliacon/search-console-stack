# Milestone gate: Web Data Toolkit v1.2 (second run)

Date: 18 December 2026. Branch `v1.2`, commit 99ec365 at the start of the gate. Skill: SKILL-milestone-gate (no
project override). The first run (`GATE-v1.2-2026-12-17.md`, ended at 884f8b7) was BLOCKED only on B4. Code changed
after it: the dashboard, the skills and knowledge base upgrade, `diagnose` outlier days, Python 3.10. This run covers
every section again for the diff 884f8b7..HEAD (26 commits).

## Entry criteria

| Criterion | Result | Evidence |
|---|---|---|
| All phases TESTER APPROVED | PASS | v1.2 run as one phase, TESTER APPROVED at a0facde (first gate). The work after it is covered here by the independent reviews in A2, A3, B3 and ENH-437 |
| Test suite green, no unexplained skips | PASS | 157 passed at 99ec365 on Python 3.9 and 3.12 |
| No open Critical or High bugs | PASS | bugd, project web-data-toolkit: 0 Critical or High open at the start (ENH-436 and ENH-437 Medium) |
| Working tree clean, work committed | PASS | git status empty at 99ec365 |
| Scope statement exists | PASS | docs/ROADMAP.md, now with S23 (dashboard) and S24 (skills and knowledge base) |

## Track A: Engineering

| Item | Result | Evidence |
|---|---|---|
| A1 ADR or decisions entry for every architectural decision | PASS | docs/decisions.md D12: the dashboard runs its own reports, served on 127.0.0.1, rebuilt when opened, Host and origin checks |
| A1 No circular dependencies or layering violations | PASS | dashboard.py imports only stats and reports (lazily); run.py on top; mcp_server calls the CLI |
| A1 Known debt written down with a repayment note | PASS | docs/decisions.md Known debt; ENH-436 remainder in ROADMAP Next |
| A2 Critical and High findings fixed | PASS | Independent code review of 884f8b7..99ec365: no Critical or High |
| A2 Medium findings fixed or ticketed | PASS | 4 Medium (movers lost losses on growing sites, one-day crash, build folders leaked, server Host and refresh) fixed in BUG-1234 and BUG-1233; 8 Low fixed in the same tickets or by design (7-day average shorter at the start, stated in the legend) |
| A2 Pre-commit hooks never bypassed | N/A | No pre-commit hooks in the repository; no commit message or command used --no-verify |
| A3 Threat model delta reviewed | PASS | New surface: a local HTTP server. Security review found 2 Medium: DNS rebinding could read the page (no Host check) and any site could force billed BigQuery rebuilds (GET refresh). Fixed (BUG-1233): Host must be 127.0.0.1 or localhost with the port, refresh is a same-origin POST, rebuild limits, CSP and frame headers on every reply. Independent re-check PASS on every claim; its 3 Lows fixed in def2309 |
| A3 Secrets scan clean, history and tree | PASS | gitleaks: no leaks (working tree and 72 commits); no credential or database file tracked |
| A3 Dependency audit | PASS | pip-audit on requirements.txt (Python 3.12): no known vulnerabilities |
| A3 Auth and input-validation paths re-reviewed | PASS | Server request handling, MCP `dashboard` arguments (`_plain`, both dates or neither), CLI dates; XSS probe with markup in queries, URLs, countries and update names: all escaped (two reviewers) |
| A3 No Critical or High security findings open | PASS | None |
| A4 Full suite green in a fresh environment | PASS | git archive of v1.2 into an empty folder: 157 passed at the start; 161 passed at def2309 on Python 3.9 and 3.12. Fresh clone, setup.sh on Python 3.12, demo, `dashboard --serve` answered on port 8765 |
| A4 Project regression suite green | PASS | tests/ including test_docs, MCP, pack, agent_check |
| A4 New behaviour has tests, coverage did not drop | PASS | Dashboard, DashboardServer (real server: hosts, origins, headers, cleanup), DashboardEdges (one day, half dates, movers), failed-build page, FindingsTitles, MCP dashboard tool. The 4 new fix tests fail on the old code (checked by stashing the fix) |
| A4 Flaky tests quarantined, not deleted | PASS | Every full run today passed; none deleted or retried |
| A4 Test registry or eval harness synced | N/A | No registry; agent_check trap labels now match kb/mistakes.md |
| A5 No new WCAG 2.2 AA violations | PASS | accesslint on dashboard.html: 12 minor at the start (empty table headers, role=button on section), fixed, re-audit 0 |
| A5 Keyboard path and visible focus | PASS | Stat tiles are focusable and pick the metric with Enter or Space; switches and the refresh button are native controls; focus-visible outline |
| A5 Alt text and AA contrast | PASS | Every chart svg has role=img and an aria-label; rise and fall colours validated (blue and red pass colour-blind separation and 3:1 contrast on the light and dark panels) |

## Track B: Product

| Item | Result | Evidence |
|---|---|---|
| B1 Maps to the roadmap outcome | PASS | ROADMAP S1 to S24 |
| B1 Scope drift written down | PASS | ROADMAP Scope drift: dashboard and knowledge base added at Pete's request |
| B1 Roadmap Now, Next, Later still true | PASS | Now: publish. Next: rest of ENH-436 for report.html, appearance on a real export, Bing key |
| B2 Traceability: criteria to passing tests | PASS | ROADMAP evidence column for S23 and S24 names the tests and reviews |
| B2 Non-goals respected | PASS | The dashboard shows numbers, not commentary; served only on the user's machine; no hosting |
| B2 Demoted items back on the roadmap or killed | PASS | ENH-436 remainder in Next |
| B3 Persona missions executed | PASS | Newcomer without credentials (README to a served dashboard) and agent user (AGENTS.md only: dashboard, then why clicks changed) |
| B3 Completed unaided | PASS | Both COMPLETED UNAIDED |
| B3 Friction notes and defects filed | PASS | 7 minor notes. One was a defect, BUG-1232 (findings titles without the comparison dates), fixed. Fixed in the docs: how to stop a background server, `--config` in AGENTS.md, the README demo sentence, the server message |
| B4 Changed screens rendered at narrow and wide widths | PASS | dashboard.html at 1280px and 500px, light and dark, demo data and a real site's data. Fixes from the renders: update marker clear of the date labels, main chart hidden below 640px where the small multiples carry it, zero-click rows out of top lists |
| B4 Critique checklist, hierarchy survives greyscale | PASS | Every change carries a sign and an arrow; colour only for direction; tables behind every chart |
| B4 Pete's sign-off on the visuals | PASS | Pete, 18 December 2026, after the dashboard preview (https://claude.ai/artifact/AbGHaoUcXv3CVBbBQLgH29) and the diagram (https://claude.ai/artifact/TUXNGvCGaPfPCSXs8xJXxw): "ok, we're good for the gate & tests to make this v1.2" |
| B5 README matches, HANDOFF current, lessons updated | PASS | README, RUNBOOK, quick start, AGENTS.md, prompts, ways to run, questions and decisions cover the dashboard; tasks/HANDOFF.md and tasks/lessons.md updated (local, gitignored) |
| B5 Bug tracker clean, fixes closed with learning | PASS | BUG-1232, 1233, 1234, 1235 and ENH-437 closed through close_bug with learning and a green verify_cmd; BUG-1233 and ENH-437 with an independent verdict. Open: ENH-436 (Medium enhancement, ROADMAP Next) |
| B5 User-facing copy follows the writing voice | PASS | New docs checked: no em dash, no Oxford comma; knowledge base wording re-checked by the independent reviewer |

## Verdict

**PASSED.** Every item is PASS or N/A with a reason.

Commit at the end of the gate: the commit that adds this report. Open for the milestone: ENH-436 (Medium enhancement,
ROADMAP Next).

## Addendum: v1.2.1 (18 December 2026)

Pete, 18 December 2026: "this can all be v1.2". The change since v1.2.0 (1335b7c): the rest of the chart pack for
`report.html` (ENH-436), BUG-1236, the session prompt and the install prompt in `docs/prompts.md`. Re-run for that
change:

| Item | Result | Evidence |
|---|---|---|
| A1 Decisions and debt | PASS | No new architecture: the report reuses the dashboard's chart. Debt row for ENH-436 removed from docs/decisions.md |
| A2 Code review | PASS | Independent review of 19e19a3: 2 Medium (daily chart paired days by position; headline window random on a tie) and 5 Low, all fixed in BUG-1236 (39b840d); the 3 new tests fail on the old code |
| A3 Security | PASS | No new input surface; review checked escaping of query and URL text in the new charts; gitleaks no leaks; pip-audit none; requirements.txt unchanged |
| A4 Regression | PASS | git archive into an empty folder: 170 passed on Python 3.9 and 3.12 |
| A5 Accessibility | PASS | accesslint on report.html: 0 violations |
| B1, B2 Roadmap and traceability | PASS | ROADMAP v1.2.1 row; ENH-436 and BUG-1236 closed with green verify commands |
| B4 Renders | PASS | report.html rendered light and dark on demo and real-site data at 1100px; fixes from the renders: grey update bands, round axis numbers, "…" on long paths, the comparison period named |
| B4 Pete's sign-off on the visuals | PASS | Report preview on demo data: https://claude.ai/artifact/5pGrZPPEJ4BXdu27Cgn9ER. Pete, 18 December 2026, in reply to the preview: "squash the work into main" |
| B5 Docs and tracker | PASS | README, tutorial, search-charts skill, prompts; install prompt identical in README and prompts (tested); tracker clean |

Verdict for v1.2.1: **PASSED.**
