# Knowledge base for agents

A short reading list for an agent that will analyse Search Console data with this repository. Read it in this order
before the first analysis; come back to `mistakes.md` before writing any conclusion.

| Read | Why |
|---|---|
| `glossary.md` | the terms the reports and findings use, defined once |
| `../skills/search-console-data/SKILL.md` | what the numbers are (tables, position maths, anonymised queries, breaks) |
| `../skills/gsc-analysis/SKILL.md` | how to run a question: playbook first, then reports, then SQL |
| `worked-example-traffic-change.md` | a full run on synthetic data: the findings, a good answer and a bad answer, and why |
| `../skills/seo-diagnosis/SKILL.md` | how to interpret a change and what evidence each explanation needs |
| `mistakes.md` | the analysis mistakes seen in real sessions, and what to do instead |
| `../skills/search-charts/SKILL.md` | when the answer needs a chart |

Everything here is brand-neutral. Site-specific values (property, brand pattern, segments, events) live only in the
user's `toolkit/config.json`, which is never committed.
