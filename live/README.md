# Live case study

The same speed-to-lead audit, running on a live CRM instead of an export. Everything here is synthetic: a fictional company's week of inbound leads in a HubSpot developer test account.

## The story

| Story day | What happens |
|---|---|
| 1-2 | A normal week. Every source is routed in seconds and reps touch leads within SLA. |
| 3 | A webinar runs. Attendees arrive through a batch import every 4 hours. |
| 3-4 | Webinar leads wait hours before anyone owns them. The agent flags routing lag. |
| 5 | Routing switches to real time. |
| 5-7 | Webinar wait drops back under its 60-minute SLA. |

Dry run of the full week here (business minutes, leads created that day):

| Day | Webinar p90 | Webinar past SLA | Diagnosis |
|---:|---:|---:|---|
| 1 | 36 | 0% | rep lag, within SLA |
| 3 | 201 | 91% | routing lag (190) vs rep lag (13) |
| 4 | 203 | 75% | routing lag |
| 5 | 16 | 0% | back to normal |

## Pieces

| File | Job |
|---|---|
| `simulate.py` | Builds the seeded week and loads the CRM as it looked at the end of a story day |
| `hubspot.py` | Standard-library HubSpot client: creates the custom contact fields, upserts leads, reads them back |
| `sla-config.json` | Business hours and SLAs for the story company |
| `diagnose.py` | Agent step: sends only the aggregated audit to Claude and writes the diagnosis |
| `../.github/workflows/live-case-study.yml` | Runs it all on GitHub Actions, on demand or every weekday morning |

## Run it

1. Add two repository secrets (Settings, then Secrets and variables, then Actions): `HUBSPOT_TOKEN` (a static-auth app token from a HubSpot developer test account, with contact read and write and contact schema read and write scopes) and `ANTHROPIC_API_KEY`.
2. Open Actions, choose **Live case study**, click **Run workflow**, enter day `1` and tick **setup** the first time.
3. Run days 2 to 7 the same way, without setup. Each run's summary page shows the agent's diagnosis and the full report.

Locally, without HubSpot:

```bash
python3 live/simulate.py --day 3 --csv out/day3.csv --state out/story.json
python3 scripts/audit_speed_to_lead.py out/day3.csv --config live/sla-config.json \
  --as-of 2026-12-09T19:00:00+05:30 --created-since 2026-12-09T00:00:00+05:30 --out out
```
