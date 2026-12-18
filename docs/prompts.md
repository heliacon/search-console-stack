# Prompt library

Prompts to paste into a coding agent such as Claude Code, Codex or Cursor, running on your own computer and opened
in this repository. [Quick start](quick-start.md#with-a-coding-agent) says why a desktop agent and not a cloud one. Each one names
the command it should lead to, so you can check that the agent did what you asked. Change the dates and names in
angle brackets.

Every prompt relies on [AGENTS.md](../AGENTS.md): the agent reads it for the steps and the rules. The rules that
matter most are read-only access, no credentials or data in commits and no guessing of the property, dates or
thresholds.

## Set up

**Install**

The same prompt as the top of the README:

```
Install the Web Data Toolkit from https://github.com/heliacon/web-data-toolkit.
Clone it, read AGENTS.md and follow its steps in order. They start by asking
me for my Search Console property, the data path, the credential method and
the dates, then check the install on demo data. Do not guess my answers.
Do not create Google credentials or projects for me. Tell me where the
credential file goes and wait for me to put it there.
Keep my data on this machine. Never commit credentials or data.
When my data is in, run the overview report for the last 28 days and
show me the cross-check note. Then start the dashboard with
python3 -m toolkit.run dashboard --serve and give me its address.
Do not open a browser.
```

**Start a session on an installed toolkit**

```
Use the Web Data Toolkit in this folder to answer my Search Console
questions. Read AGENTS.md, then kb/README.md. Use its playbooks and
reports, not your own SQL. Quote the findings as written, with both
periods' dates, the search type and the limits. A Google update is
timing, not cause. Keep my data on this machine. Do not open a browser.
```

**Pull the history from the API**

```
Follow AGENTS.md step 4 to pull my Search Console history through the API for
<sc-domain:example.com> from <2025-08-01>. Run basic_check.py after the pull and show me
the days, rows and totals it reports.
```

**Set up the daily BigQuery copy**

```
Set up the BigQuery-to-local path from AGENTS.md for project <my-project> and dataset
<searchconsole>. Use my service account file in GSC-setup. Copy the last 7 days, then
show me basic_check.py. Tell me how to run it every day. Do not schedule it yourself.
```

**Make the config**

```
Copy toolkit/config.example.json to toolkit/config.json and fill it in with me, as in
AGENTS.md "Set up the config once". Ask me each question. Do not guess. Then run the
overview report for the last 28 days and show me the cross-check note.
```

**Set the page segments from evidence** - leads to `run segment_helper`

```
Run segment_helper for the last 28 days and show me how my URLs group by impressions
and how much falls into "other". Suggest segment patterns from what you see, then wait
for me to agree before you change the config.
```

**Check the brand pattern** - leads to `run brand_helper`

```
Run brand_helper for the last 90 days. Show me the queries it flags as possible brand
variants or misspellings. Do not change the brand pattern yourself.
```

## Ask questions

**Why did traffic change?** - leads to `ask traffic_change`

```
Why did clicks change between <2026-11-01> and <2026-11-28> against the 28 days before?
Use the traffic_change playbook. Lead with the findings in order, keep the numbers as
written and put the limits next to the headline.
```

**Is the change real? Where and when did it start?** - leads to `ask diagnose`

```
Run the diagnose playbook for <2026-11-10> to <2026-11-30>. Tell me at which level it
stopped and why. If a segment is significant, tell me the pages and queries inside it.
```

**Did a Google update hit us?** - leads to `ask update_impact`

```
Did the <November 2026 core update> affect us? First run events sync to check the
update dates against Google's Search Status Dashboard and tell me about differences.
Then run update_impact for <2026-10-01> to <2026-11-30>. Timing is not cause: tell me
which pages moved inside the window and whether they also moved before it.
```

**How are we doing against last year?** - leads to `ask yoy_health`

```
How are we doing against the same weekdays last year for <September to November 2026>?
Use yoy_health. Tell me whether seasonality can be settled with the years we have.
```

**Are we showing for fewer pages or searches?** - leads to `ask visibility`

```
Are we showing for fewer pages or searches in <November 2026>? Use the visibility
playbook and give me the change by segment against the previous period and last year.
```

**What happened on one day?** - leads to `run outlier_days`, then `run outlier_drivers`

```
Find the outlier days between <2026-10-01> and <2026-11-30>. For the largest one, run
outlier_drivers and tell me which pages and queries explain it.
```

**Why did click rate fall?** - leads to `run ctr_drivers`, `run devices`, `run appearance`

```
Click rate fell between <period> and <period>. Run ctr_drivers and tell me how much is
position mix and how much is click rate at the same position. Then check devices. If we
are on BigQuery, run appearance too. Its rows overlap.
```

**Which pages are new, lost or shrinking?** - leads to `run page_lifecycle`

```
Run page_lifecycle for <2026-11-01> to <2026-11-28> and show me new, lost, growing and
shrinking pages by segment with the clicks each group accounts for.
```

**Compare several sites** - leads to `portfolio`

```
Run the overview report for every config in <configs/> for <2026-11-01> to <2026-11-28>
with portfolio. Give me one table with all the sites.
```

## Keep it going

**Weekly refresh with alerts** - leads to `refresh --alert-drop`

```
Run refresh for the latest 28 days. Alert me on any segment whose clicks per day fall
by at least <20>%. Show me the changes since the last refresh. Do not pick a different
threshold.
```

**Check the numbers before a report** - leads to `check`

```
Before you report any numbers, run check. If a known period changed, stop and tell me
which one and by how much.
```

**Record a closed period** - leads to `record`

```
Record <October 2026> as a known period so later checks can catch changed data.
```

**Add a site change to the timeline** - leads to `event add`

```
Add an event: on <2026-11-12> we <released a new product page template>. Use the kind
<release>.
```

**Did our releases change anything?** - leads to `impact`

```
Run impact for <2026-09-01> to <2026-11-30> and tell me, for each release, test,
migration or update in the timeline, the change after it against the same days before,
with the test result.
```

## Show the results

**Make the report page** - leads to `render`

```
Render the last run folder as an HTML report and tell me where report.html is.
```

**See the latest numbers** - leads to `dashboard --serve`

```
Start the dashboard on my machine and tell me the address. Do not open a browser.
```

**Take the results to a chat app** - leads to `pack`

```
Pack the last run folder for me with --redact-queries and tell me where the file is.
Do not upload it anywhere.
```

**Estimate the BigQuery cost first** - leads to `ask ... --estimate`

```
Before you run the diagnose playbook on BigQuery for <dates>, run it with --estimate
and tell me the size. Wait for me before you run it.
```

## Write your own

A good prompt for this toolkit names the question, the dates and the comparison. It leaves the method to the
playbook. Ask the agent to keep the numbers as the findings write them and to put the limits next to the headline.
If the agent says an update or an event caused a change, ask it for the `update_impact` evidence.
