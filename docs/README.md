# Web Data Toolkit docs

The docs live in the repository, so they change with the code and match the version you have.

## Start here

| Page | For |
|---|---|
| [Quick start](quick-start.md) | Try it on demo data in 2 minutes, then connect your own property |
| [Tutorial: diagnose a drop](tutorial.md) | The analysis order that stops wrong conclusions, on data you can check |
| [Prompt library](prompts.md) | Prompts to paste into a coding agent for set-up, questions and routines |
| [Credentials](credentials.md) | Getting Google access for each path: OAuth, service account, bulk export, `gcloud` |
| [Questions it answers](questions.md) | Each common question and the playbook, report or SQL file that answers it |
| [Ways to run it](ways-to-run.md) | Local database, BigQuery with the CLI, BigQuery through MCP, local models |

## Reference

| Page | For |
|---|---|
| [README](../README.md) | What the toolkit is, install, credentials, the SQL reports |
| [AGENTS.md](../AGENTS.md) | The steps and rules a coding agent follows |
| [RUNBOOK.md](../RUNBOOK.md) | Every command, for running it yourself without an agent |
| [kb/glossary.md](../kb/glossary.md) | Search Console terms as the toolkit uses them |
| [kb/mistakes.md](../kb/mistakes.md) | Mistakes that lead to wrong conclusions and the check for each |
| [kb/worked-example-traffic-change.md](../kb/worked-example-traffic-change.md) | A traffic change explained from start to finish |
| [skills/](../skills/) | Skills for agents: analysis, charts, Search Console data facts, diagnosis |

## Commands at a glance

```
python3 -m toolkit.demo                     demo data in demo/
python3 -m toolkit.run playbooks            the questions the toolkit answers
python3 -m toolkit.run ask <playbook> ...   answer one: numbered findings and limits
python3 -m toolkit.run list                 the reports behind the playbooks
python3 -m toolkit.run run <report> ...     one report
python3 -m toolkit.run render runs/<dir>    an HTML page with charts and tables
python3 -m toolkit.run pack runs/<dir>      one Markdown file to upload to a chat app
python3 toolkit/mcp_server.py --config ... the toolkit as MCP tools for a chat app
python3 -m toolkit.run check                stop if recorded numbers changed
```
