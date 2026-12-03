# Sample agent answer

*Prompt:* "Run the speed-to-lead audit on sample/leads.csv with sample/sla-config.json and tell me the three things to fix first."

*What the agent read:* `summary.json` and `alerts.json` only. It did not open the lead rows.

---

I ran the audit on 400 leads from November (396 usable). The typical lead gets a first touch in about 23 business minutes, which is healthy. The tail is where the trouble sits: the p90 lead waited 329 business minutes, and 31% of leads missed their SLA, including 14 that nobody has touched yet.

Three things to fix, in order:

| # | Finding | What is causing it | Fix |
|---|---|---|---|
| 1 | Webinar leads: 65% miss the 240-minute SLA, p90 of 406 business minutes | Routing, not reps. Routing lag p90 is 364 minutes against rep lag of 97. The pattern fits a batch import every few hours. | Route webinar attendees as they register or on a 15-minute sync, and auto-assign on import. |
| 2 | 14 leads with no first touch, past SLA | No sweep for unowned or forgotten leads; six leads in the export have no owner at all | Add a daily job that reassigns any untouched lead older than its SLA and alerts the new owner in Slack. |
| 3 | One owner's rep-lag p90 is 337 business minutes, 2.3× the team's 145 | Load or coverage for that owner (70% of their leads breached) | Check their share of the round robin and time off before anything else; rebalance if their load is above average. |

Two smaller notes. Demo requests breach 32% of the time against a tight 15-minute SLA, mostly from rep lag; an instant Slack alert to the owner usually closes most of that gap. And 34% of leads arrive outside business hours, so an automatic acknowledgement with a booking link would help those buyers more than faster reps.

Data quality is good enough to act on: 4 rows were excluded (2 bad timestamps, 2 touches logged before creation), and 20 rows lack a routing time, so their wait counts in the totals but not in the routing split.

Full detail: `out/report.md`.
