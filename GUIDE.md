# Step-by-step guide: run the speed-to-lead audit on your own data

This takes about 20 minutes the first time. You need Python 3.9 or newer and a CSV export from your CRM. No packages, no API keys.

## 1. Get the skill

```bash
git clone https://github.com/PyDaft/speed-to-lead-sla-auditor.git
cd speed-to-lead-sla-auditor
```

To use it as an agent skill, copy the folder into your agent's skills directory:

| Agent | Where to copy it |
|---|---|
| Claude Code | `~/.claude/skills/speed-to-lead-sla-auditor/` (all projects) or `.claude/skills/` in one project |
| Gemini CLI, Cursor and other Agent Skills hosts | the host's skills folder, or point the agent at `SKILL.md` |

## 2. Try it on the sample first

```bash
python3 scripts/audit_speed_to_lead.py sample/leads.csv --config sample/sla-config.json --out out
```

Open `out/report.md`. It should match [`sample/output/report.md`](sample/output/report.md). If it does, your machine is ready.

## 3. Export your leads

You need one row per lead with these fields. The column names do not have to match; you map them in step 4.

| Field | Required | HubSpot (contacts or leads) | Salesforce (Lead report) | Zoho / Pipedrive / Attio |
|---|---|---|---|---|
| `lead_id` | yes | Record ID | Lead ID | Record ID |
| `created_at` | yes | Create date | Created Date | Created time |
| `first_touch_at` | yes | First outreach date, or first logged call or email | First call or email activity date (often a custom field or a report on Activities) | First activity date |
| `routed_at` | recommended | Lead owner assigned date (or "became an SQL" timestamp if you route on that) | Owner assignment date from field history | Owner change date |
| `owner` | recommended | Contact owner | Lead Owner | Owner |
| `source` | recommended | Original source, or your own lead source property | Lead Source | Source |
| `segment` | optional | Company size or tier | Employee range or segment | Segment |

Two practical notes:

- **First touch should be a system event.** A logged call, a sent sequence email or a meeting booked. Manual "contacted" dates are often filled in late.
- **Export a closed window**, such as last month. Leads created a few minutes before the export cannot have been touched yet; set `as_of` in the config to the export time so they are judged fairly.

## 4. Write your config

Copy the sample and edit it:

```bash
cp sample/sla-config.json my-config.json
```

| Key | What to set |
|---|---|
| `timezone` | Your team's timezone, as an IANA name (`Asia/Kolkata`, `America/New_York`) or an offset (`+05:30`). Timestamps without an offset are read in this zone. |
| `business_hours` | When the team is expected to respond, for example `09:30` to `18:30` |
| `workdays` | Usually `Mon` to `Fri` |
| `holidays` | Dates the team is off, as `YYYY-MM-DD` |
| `sla_minutes` | Target in business minutes per source name (lowercase), plus a `default` |
| `as_of` | The export time, so untouched leads are judged up to that moment |
| `columns` | Map each field to your CSV's header, for example `"created_at": "Create Date"` |

On Windows, if the IANA timezone fails to load, use the offset form (`+05:30`) or run `pip install tzdata`.

## 5. Run the audit

```bash
python3 scripts/audit_speed_to_lead.py my-leads.csv --config my-config.json --out out
```

Add `--hash-owners` if the report will be shared beyond the sales leadership team.

## 6. Read the results

1. **Alerts first** (`out/alerts.json`, also at the top of the report). Each one names a source or owner, how many leads were affected and a diagnosis.
2. **Routing or reps?** In the "By source" table, compare Routing p90 with Rep p90. Whichever is larger is where the fix belongs. [`references/playbook.md`](references/playbook.md) lists the usual fixes.
3. **Business minutes vs calendar hours.** A big gap means buyers arrive out of hours. That calls for an instant acknowledgement or coverage, not faster reps.
4. **Data quality.** If more than about 5% of rows were excluded, fix the CRM's timestamps before acting on the numbers.

Or ask your agent: *"Run the speed-to-lead audit on my-leads.csv with my-config.json and tell me the three things to fix first."* An example answer is in [`sample/output/agent-summary.md`](sample/output/agent-summary.md).

## 7. Make it a habit

- Run it monthly on the previous month and keep the `summary.json` files; comparing p90 month on month shows whether a fix worked.
- Post `report.md` to the RevOps channel in Slack or a Notion page, and file one ticket in Linear or Jira per high alert.
- To run it in CI or a scheduler, call the script on a fresh export and fail the job if `alerts.json` contains a `high` alert.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Missing required columns` | Map your headers under `columns` in the config |
| Many `unparseable_timestamp` rows | Export ISO timestamps (`2026-11-02 10:00:00` or `2026-11-02T10:00:00Z`); `DD/MM/YYYY HH:MM` also works |
| Every source says "no routed_at timestamps" | Your export lacks an assignment time; the rest of the audit still holds |
| Numbers look shifted by hours | Check `timezone`; CRM exports are often in UTC with a `Z` suffix, which the script converts |
