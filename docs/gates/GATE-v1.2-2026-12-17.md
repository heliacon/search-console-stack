# Milestone gate: Web Data Toolkit v1.2

Date: 17 December 2026. Branch `v1.2`, commit a0facde at the start of the gate. Skill: SKILL-milestone-gate (no
project override).

## Entry criteria

| Criterion | Result | Evidence |
|---|---|---|
| All phases TESTER APPROVED | PASS | v1.2 run as one phase. Tester rejected at 8c7bb05 on S21 (evidence outside the repo), fixed with docs/questions.md and a test, then TESTER APPROVED at a0facde: 20 PASS, S8 and S12 PARTIAL with the gaps stated in ROADMAP.md |
| Test suite green, no unexplained skips | PASS | 141 passed; one conditional skip with its reason in the code (no sqlite3 shell) |
| No open Critical or High bugs | PASS | 17 tickets for the project in bugd, 0 open |
| Working tree clean, work committed | PASS | git status empty at a0facde |
| Scope statement exists | PASS | docs/ROADMAP.md, written after the work from the article, the gap list and Pete's requests, and says so |

## Track A: Engineering

| Item | Result | Evidence |
|---|---|---|
| A1 ADR or decisions entry for every architectural decision | PASS | docs/decisions.md: D1 to D11, written after the work and saying so |
| A1 No circular dependencies or layering violations | PASS | Import graph of toolkit/: no cycle; run.py on top, reports, stats and dialect at the bottom |
| A1 Known debt written down with a repayment note | PASS | docs/decisions.md, Known debt: 6 items, each with a ticket or ROADMAP entry |
| A2 Critical and High findings fixed | PASS | Review of the 13 commits after the earlier reviews found 1 High (BUG-1227, my own BUG-1219 fix dropped step-change breaks): fixed in f7ab8f0; independent re-check PASS on 18 edge cases. Earlier Highs BUG-1213, 1214, 1215, 1220, 1222 closed |
| A2 Medium findings fixed or ticketed | PASS | Fixed: BUG-1226, 1228, 1230. Ticketed: BUG-1224 (owner decision), 1225, 1229 (pre-existing, plus the placeholder-date crash) |
| A2 Pre-commit hooks never bypassed | N/A | The repository has no pre-commit hooks; no commit used --no-verify |
| A3 Threat model delta reviewed | PASS | New surfaces: MCP server (stdio, read-only tools, option-like values refused), pack (data leaves only by the user's choice, redaction with an independent PASS), agent_check (runs only read verbs on the demo config), events sync (read-only fetch unless --write), bq with dry run and cost cap. Reviewed by the security reviewer; BUG-1220, 1221 fixed |
| A3 Secrets scan clean, history and tree | PASS | gitleaks: 48 commits and the working tree, no leaks; no credential or database file tracked |
| A3 Dependency audit | PASS | pip-audit on requirements.txt: none introduced (file unchanged except a comment). Pre-existing: on Python 3.9 only requests 2.32.5 and urllib3 2.6.3 install, with advisories; fixed versions need 3.10. BUG-1224, owner decision |
| A3 Auth and input-validation paths re-reviewed | PASS | MCP inputs, CLI arguments, pack redaction and SQL quoting reviewed by the security reviewer; fixes re-checked |
| A3 No Critical or High security findings open | PASS | None open; BUG-1224 is Medium |
| A4 Full suite green in a fresh environment | PASS | git archive of v1.2 into an empty folder: 141 passed at the gate start; 147 passed at 884f8b7 |
| A4 Project regression suite green | PASS | tests/ is the project suite, including test_docs (quoted output) and the MCP and pack tests |
| A4 New behaviour has tests, coverage did not drop | PASS | In-process line coverage of toolkit/: 41% on main, 44% on v1.2 with 2.9 times the code; most tests drive the CLI in a subprocess, uncounted in both |
| A4 Flaky tests quarantined, not deleted | PASS | No flaky test seen in about 30 full runs today; none deleted or retried |
| A4 Test registry or eval harness synced | N/A | No registry. agent_check results for local models are recorded in docs/ways-to-run.md |
| A5 No new WCAG 2.2 AA violations | PASS | accesslint on a report with every chart type: 21 violations (7 serious) at the gate start, BUG-1226 fixed, re-audit 0 |
| A5 Keyboard path and visible focus | PASS | Tables focusable scroll regions, details and summary by keyboard, focus-visible outline; chart tooltips are hover-only but every chart has its table |
| A5 Alt text and AA contrast | PASS | Every chart svg has role=img and an aria-label; no contrast violations; palette from the search-charts skill |

## Track B: Product

| Item | Result | Evidence |
|---|---|---|
| B1 Maps to the roadmap outcome | PASS | docs/ROADMAP.md S1 to S22; TESTER APPROVED |
| B1 Scope drift written down | PASS | docs/ROADMAP.md, Scope drift |
| B1 Roadmap Now, Next, Later still true | PASS | Updated with BUG-1224 and BUG-1225 |
| B2 Traceability: criteria to passing tests | PASS | ROADMAP evidence column; tester ran every named test and command: 20 PASS, S8 and S12 PARTIAL with stated gaps |
| B2 Non-goals respected | PASS | No agent-written commentary, no hosted copy of data, no conversion joins, no hourly data, Bing still experimental |
| B2 Demoted items back on the roadmap or killed | PASS | Appearance on a real export and the diagnose outlier figure are in Next |
| B3 Persona missions executed | PASS | Newcomer (README to demo to chart, no credentials) and agent user (AGENTS.md only, 'did the core update hit us') |
| B3 Completed unaided | PASS | Both MISSION COMPLETED UNAIDED; every quoted number matched |
| B3 Friction notes and defects filed | PASS | BUG-1225 (2 major, 9 minor friction notes) |
| B4 Changed screens rendered at narrow and wide widths | PASS | report.html at 1100px and Chrome's narrowest 500px, light and dark; DOM probe: no page overflow. BUG-1230 fixed for phones below 480px |
| B4 Critique checklist, hierarchy survives greyscale | PASS | Greyscale render: every rise and fall carries a signed label; legends and tables carry the rest |
| B4 Pete's sign-off on the visuals | PENDING | Charts: https://claude.ai/artifact/EfbKGFzdsU6wt6PYgzcsUc (version 2). Diagram: https://claude.ai/artifact/TUXNGvCGaPfPCSXs8xJXxw (version 2). Cannot be self-approved |
| B5 README matches, HANDOFF current, lessons updated | PASS | README checked by the docs review, test_docs and both personas. tasks/HANDOFF.md and tasks/lessons.md written, kept local (tasks/ is gitignored: working notes, public repository) |
| B5 Bug tracker clean, fixes closed with learning | PASS | All fixes closed through close_bug with learning and verify; open: BUG-1224, 1225, 1229, each Medium or Low and on the roadmap |
| B5 User-facing copy follows the writing voice | PASS | De-slop pass on all docs, code comments and SQL; no em dash or ', and' left in the docs |

## Verdict

**BLOCKED (items: B4 Pete's sign-off on the visuals).** Every other item is PASS or N/A with a reason. The gate
re-issues as PASSED when Pete signs off on the two links in B4.

Commit at the end of the gate: 884f8b7. Open tickets for the milestone: BUG-1224 (Medium, needs Pete's decision on the
minimum Python), BUG-1225 (Medium), BUG-1229 (Low).
