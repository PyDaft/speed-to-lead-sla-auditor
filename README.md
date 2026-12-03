# speed-to-lead-sla-auditor

Find where inbound leads wait, routing or reps, before the buyer goes cold.

![Architecture: inputs, deterministic auditor, agent diagnosis, RevOps outputs](assets/architecture.png)

<details>
<summary><b>Architecture v2: plug in any source, runner or destination</b></summary>

![Architecture v2: any source through an adapter into the same engine, agent and outputs](assets/architecture-v2.png)

Every source becomes the same lead rows through a small adapter (CSV and HubSpot are built in). The engine, the agent and the outputs do not change when the source does. The running case study is in [`live/`](live).
</details>

A small agent skill with a real engine underneath. It reads a CRM lead export, measures response time in **business minutes**, and splits each wait into **routing lag** (created to routed) and **rep lag** (routed to first touch). It reports p50, p90 and p99 by source, owner and segment, lists SLA breaches and leads nobody touched, and flags data-quality problems.

- Standard-library Python, no API keys, runs in under a second
- The agent reads only aggregates, never raw lead rows
- Works in Claude Code, Gemini CLI, Cursor and any agent that reads `SKILL.md`

## Quick start

```bash
python3 scripts/audit_speed_to_lead.py sample/leads.csv --config sample/sla-config.json --out out
```

```
396 leads · p50 23.0 / p90 328.6 business min · breach 31.3% · 6 alerts -> out/report.md
```

## What the sample report says

From [`sample/output/report.md`](sample/output/report.md):

| Source | Leads | SLA (min) | p50 | p90 | Breach % | Routing p90 | Rep p90 | Diagnosis |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| webinar | 63 | 240 | 281 | 406 | 65.1 | 364 | 96.8 | routing lag dominates |
| demo_request | 103 | 15 | 9 | 29.8 | 32.0 | 3.4 | 25.7 | rep lag dominates |
| free_trial | 123 | 60 | 25.1 | 103 | 26.0 | 3.5 | 104 | rep lag dominates |

The webinar problem is a batch import, not slow reps, and the audit says so. See the [sample agent answer](sample/output/agent-summary.md) for how an agent turns this into three fixes.

## Install as an agent skill

```bash
git clone https://github.com/PyDaft/speed-to-lead-sla-auditor.git ~/.claude/skills/speed-to-lead-sla-auditor
```

For Gemini CLI, Cursor or another agent, clone it into that agent's skills folder or point it at `SKILL.md`.

## Files

| Path | What it is |
|---|---|
| [`SKILL.md`](SKILL.md) | Instructions the agent follows |
| [`CONCEPT.md`](CONCEPT.md) | Explainer: the problem, the method and what is out of scope |
| [`GUIDE.md`](GUIDE.md) | Step-by-step guide to run it on your own CRM export |
| [`scripts/audit_speed_to_lead.py`](scripts/audit_speed_to_lead.py) | The deterministic engine |
| [`references/playbook.md`](references/playbook.md) | Finding-to-fix playbook the agent applies |
| [`sample/`](sample) | Synthetic leads, config, generator and the sample output |
| [`docs/PRD.md`](docs/PRD.md) | The short product requirements doc this was built from |
| [`docs/validation-summary.md`](docs/validation-summary.md) | Why this skill was built, scored with RICE and a pre-mortem alongside its two sister skills |
| [`tools/diagram/`](tools/diagram) | Regenerates `assets/architecture.png` from `assets/architecture.json` |
| [`tests/`](tests) | `python3 -m unittest discover -s tests` |

## Inputs

| Column | Required | Notes |
|---|---|---|
| `lead_id`, `created_at`, `first_touch_at` | yes | Timestamps in ISO format, with or without offset |
| `routed_at` | recommended | Without it, routing and rep lag cannot be separated |
| `owner`, `source`, `segment` | recommended | Use `--hash-owners` to hide rep names |

Config: timezone, business hours, workdays, holidays, SLA minutes per source and a column map. See [`sample/sla-config.json`](sample/sla-config.json).

## Related

One of three code-level GTM skills (sister repos: [event-schema-drift](https://github.com/PyDaft/event-schema-drift) · [account-identity-resolver](https://github.com/PyDaft/account-identity-resolver)), and the tail-latency module of the [Bowtie Revenue Observer](https://github.com/PyDaft/bowtie-revenue-observer).

## Credits

The diagram is generated with `python3 tools/diagram/render.py assets/architecture.json` (needs Playwright). Tool logos come from [Simple Icons](https://simpleicons.org) (CC0) and are trademarks of their owners, shown only to indicate compatibility; tools without a Simple Icons entry appear as plain letter badges. All sample data is synthetic. MIT licensed. Built by [Abhineet Gupta](https://www.linkedin.com/in/abhineetgupta).
