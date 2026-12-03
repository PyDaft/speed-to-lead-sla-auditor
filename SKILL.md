---
name: speed-to-lead-sla-auditor
description: Audit inbound lead response time from a CRM CSV export. Measures business-hours wait (p50, p90, p99) by source, owner and segment, splits routing lag from rep lag, and lists SLA breaches and untouched leads. Use when someone asks about speed to lead, lead response time, SLA breaches, slow follow-up, or whether routing or reps cause delays.
license: MIT
metadata:
  version: 0.1.0
  author: Abhineet Gupta (PyDaft)
  category: revops
  tags: [speed-to-lead, sla, lead-routing, revops, inbound]
---

# Speed-to-lead SLA auditor

This skill measures how long inbound leads waited for a first human touch and tells the team where the wait comes from. The arithmetic lives in a deterministic Python script. Your job is to run it, read its aggregated output, and turn the findings into a short, specific diagnosis.

## When to use

- "How fast are we following up on inbound leads?"
- "Are we meeting our speed-to-lead SLA?"
- "Is slow follow-up a routing problem or a rep problem?"
- "Which leads did nobody touch?"

Do not use it to design routing rules or score leads. It audits what happened.

## Inputs

1. A CSV export with one row per lead. Required columns: `lead_id`, `created_at`, `first_touch_at`. Recommended: `routed_at`, `owner`, `source`, `segment`.
2. A config JSON (copy `sample/sla-config.json`): timezone, business hours, workdays, holidays, SLA minutes per source, and a `columns` map if the export uses other column names.

If the user has no `routed_at` column, the audit still runs; say that routing lag and rep lag cannot be separated.

## Run it

```bash
python3 "${CLAUDE_SKILL_DIR:-.}/scripts/audit_speed_to_lead.py" "<leads.csv>" \
  --config "<sla-config.json>" --out "<out-dir>" [--hash-owners]
```

Use `--hash-owners` when the user does not want rep names in the output. To see the skill work before touching real data, run it on `sample/leads.csv` with `sample/sla-config.json`.

## Privacy rules

- Never open or print the raw lead CSV. Treat the script as a black box.
- Read only `<out-dir>/summary.json` and `<out-dir>/alerts.json`.
- Quote lead IDs, never names or emails.

## How to read the output

1. Start with `alerts.json`. It is ranked by severity, then by leads affected.
2. For each source alert, read its `diagnosis`:
   - **routing lag dominates**: the wait happens before a rep owns the lead. Look at assignment rules, round-robin gaps, queues and batch imports.
   - **rep lag dominates**: the lead reached a rep and sat. Look at alerting, working hours coverage and rep load.
   - **mixed**: both are slow; fix routing first, because it is usually cheaper.
3. Compare `business_minutes` with `calendar_hours`. A large gap means after-hours and weekend leads; the fix is coverage or an instant acknowledgement, not rep speed.
4. Check `data_quality`. More than 5% excluded rows means the CRM is not capturing timestamps reliably; say so before drawing conclusions.

The playbook in [references/playbook.md](references/playbook.md) maps each finding to fixes.

## What to give the user

- Three to five sentences: headline numbers, the worst source and why, and the biggest single fix.
- A short table of alerts with one recommended action each.
- The path to `report.md` for the full detail.

Keep the tone calm and specific. Name the source, the number and the fix. Do not blame individual reps; frame owner findings as coverage or load questions.
