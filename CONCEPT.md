# Concept note: speed-to-lead SLA auditor

## The problem, in plain terms

When a buyer fills in a demo form, the clock starts for them straight away. Most sales teams know that a fast reply matters, and most can show an average response time on a dashboard. I think that average hides the two things a RevOps lead actually needs to know.

The first is the tail. An average of 20 minutes can sit on top of a long tail of leads that waited a day or more, and those are often the leads that went to a competitor. Percentiles (p50, p90, p99) show the tail directly.

The second is the source of the delay. LeanData describes lead response time as lead processing time plus representative response time. Those two halves have different owners and different fixes. Processing time is a systems question: assignment rules, queues and batch imports. Rep response time is a people and tooling question: alerts, coverage and load. A single number cannot say which one is broken, so teams often coach reps when the real fix is a routing rule.

There is also a measurement trap. A lead created at 6 pm on a Friday and called at 10 am on Monday waited 64 calendar hours, but only one working hour. Judging that rep on calendar time is unfair; ignoring the buyer's 64 hours is also a mistake. The audit shows both.

## How the skill works

The skill has two layers.

**A deterministic engine** (`scripts/audit_speed_to_lead.py`) does all of the arithmetic. It parses mixed timestamp formats, converts them into one timezone, counts only working minutes against a calendar of hours, workdays and holidays, and computes percentiles, breach rates and the routing-versus-rep split by source, owner and segment. It also checks data quality: unparseable timestamps, touches logged before creation and leads with no owner. It writes three files: a readable report, a JSON summary and a ranked list of alerts.

**An agent layer** (`SKILL.md` and `references/playbook.md`) tells a coding agent how to run the engine, which files to read, and how to turn each finding into a specific fix. The agent never reads the raw lead rows. It sees only aggregates and lead IDs, which keeps customer data on the machine and keeps the model's job to what models do well: explaining, prioritising and drafting.

From my perspective, that split is the main idea behind this repo. Numbers that drive decisions should come from code that gives the same answer every time; the language model should explain those numbers, not invent them.

## What the sample shows

The synthetic sample (400 leads over November 2026, Mumbai business hours) carries two problems on purpose, and the audit finds both:

- **Webinar leads** wait a p90 of about 406 business minutes against a 240-minute SLA. The split shows routing lag of about 364 minutes and rep lag of about 97, so the fix is the batch import, not the reps.
- **One owner** has a rep-lag p90 more than twice that of the rest of the team. That is a coverage or load question for the manager.

It also flags 14 leads nobody touched and a handful of rows with bad timestamps, which is what real exports look like.

## Out of scope

- Live CRM connectors. The skill reads exports, so it works with any CRM and needs no credentials.
- Touches after the first one, and lead scoring or routing design. Other skills cover those well.
- Per-team business hours. Version 1 uses one calendar and says so in the report.

## Where it leads

This is the tail-latency module of the Bowtie Revenue Observer, which looks at the whole revenue bowtie: where deals stall, how quickly product-qualified leads get a human touch, and which signals predict a win. The same business-minutes clock and percentile logic will measure PQL follow-up and stage cycle times there.
