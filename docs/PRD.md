# PRD: speed-to-lead-sla-auditor

**Status:** Approved for build · **Parent project:** Bowtie Revenue Observer (tail-latency monitor) · **Decision:** GO · RICE 6.4/10

## Problem

When an inbound lead raises a hand, the RevOps lead wants to know how long that buyer actually waited and where the wait came from, so the team fixes the right thing: the routing rules or the reps.

Most teams track a single average response time. An average hides the slow tail, and it mixes two different delays. LeanData describes lead response time as lead processing time plus representative response time. The first is a systems problem and the second is a people problem, and a single number cannot tell them apart. Business hours add a second distortion: a lead created at 6 pm Friday and touched at 10 am Monday waited 64 calendar hours but only one working hour.

## Users

| Segment | Pain | How they would use it |
|---|---|---|
| RevOps and sales ops | Cannot prove whether slow follow-up is routing or reps | Monthly SLA audit from a CRM export |
| Heads of sales and SDR managers | See averages, miss the leads that waited two days | Rep-level p90 and breach list before a team review |
| GTM consultants (me) | Need a fast, credible first audit for a new client | Run on day one of an engagement |

## Scope

### Inputs

- `leads.csv`: one row per lead. Required columns: `lead_id`, `created_at`, `first_touch_at`. Optional: `routed_at`, `owner`, `source`, `segment`. Column names can be remapped in the config.
- `sla-config.json`: timezone, business hours, workdays, holidays, SLA targets in minutes by source (with a default), and the column map.

### Checks and metrics

1. Elapsed minutes and business minutes for each lead
2. Processing lag (created to routed) and rep lag (routed to first touch), when `routed_at` exists
3. p50, p90 and p99 by source, owner and segment
4. SLA breach rate against each source's target
5. Untouched leads: no first touch and older than their SLA at the export time
6. After-hours share: leads created outside business hours
7. Data quality: unparseable timestamps, touch before creation, missing owner
8. A diagnosis line per source: "routing lag dominates" when processing p90 is larger than rep p90, else "rep lag dominates"

### Outputs

- `report.md`: headline numbers, tables by source and owner, top 10 slowest leads by ID, data-quality notes
- `summary.json`: every aggregate, for the agent to read
- `alerts.json`: one entry per breach group, ranked by number of leads affected

### Command

```
python3 scripts/audit_speed_to_lead.py sample/leads.csv --config sample/sla-config.json --out out/
```

## Agent behaviour (SKILL.md)

The agent runs the script, reads only `summary.json` and `alerts.json`, and never opens the raw CSV. It explains the two or three findings that matter most, names whether routing or reps drive the delay, and proposes one concrete fix per finding (a routing rule, an alert or a coverage change).

## Success criteria

- Runs on the 400-row sample in under two seconds with the standard library only
- Business-minute calculation passes tests for weekends, holidays, overnight gaps and leads created outside hours
- Report readable by a sales manager without explanation

## Out of scope

- Live CRM connectors (CSV exports only)
- Multi-touch analysis beyond the first touch
- Lead scoring or routing design (other skills cover that)

## Risks

| Risk | Mitigation |
|---|---|
| Timezone confusion between CRM export and business hours | Config takes an explicit timezone; timestamps without offsets are assumed to be in it, and the report states that assumption |
| Business hours differ by team or region | Per-segment hours planned for v2; v1 uses one calendar and says so |
| Owner names in output leak personal data | Owners appear as given in the export; a `--hash-owners` flag replaces them with stable short hashes |

## Acceptance tests

- A lead created Friday 18:00 and touched Monday 10:00, with hours 09:00 to 18:00 Monday to Friday, scores 60 business minutes
- A lead with `first_touch_at` before `created_at` is flagged as a data-quality issue and left out of percentiles
- An untouched lead older than its SLA appears in `alerts.json`
