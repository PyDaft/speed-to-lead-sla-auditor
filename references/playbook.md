# Speed-to-lead playbook

How to turn each finding into an action. Use the first row that matches.

| Finding | Likely cause | First fix | How to confirm it worked |
|---|---|---|---|
| Routing lag dominates for one source | Leads arrive by batch import (webinars, events, list uploads) or wait in an unowned queue | Route that source in real time; if imports must stay batched, shorten the interval and auto-assign on import | Routing p90 for the source falls below 10% of its SLA |
| Routing lag dominates everywhere | Assignment rules miss common cases (new territory, no matching owner) and fall to a default queue | Add a catch-all owner with an alert; review rules for unmatched records | `missing_owner` count drops; routing p90 under 5 minutes |
| Rep lag dominates for one source | Reps do not see this source as urgent, or it lands in a channel they do not watch | Alert the owner where they work (Slack, mobile push); raise the source's priority in their task list | Rep p90 for the source falls; breach rate halves |
| Rep lag dominates for one owner | Load imbalance, time off, or a part-time owner in the rotation | Rebalance the round robin; pause rotation during leave | Owner's rep-lag p90 within 1.5× of the team p90 |
| Large gap between business minutes and calendar hours | Many leads arrive at night or on weekends | Instant acknowledgement plus a booking link; consider follow-the-sun coverage for demo requests | After-hours leads booked before the next working morning |
| Untouched leads past SLA | Leads with no owner, owners who left, or leads created by integrations that skip routing | Add a daily sweep that reassigns untouched leads older than their SLA | Untouched count at zero for two weeks |
| High data-quality exclusions | CRM does not stamp first touch reliably (calls logged late, emails from personal inboxes) | Define "first touch" as a system event (first logged call or sequence step), not a manual field | Excluded rows under 2% |

## Benchmarks to quote with care

Response-time studies vary widely in method. Use the team's own data first: compare conversion for leads touched inside SLA with those touched outside it, using the same export joined to opportunity outcomes. That number persuades a sales leader more than any industry benchmark.

## SLA starting points

If the team has no SLAs yet, these are sensible first targets in business minutes, to be tuned against their own conversion data:

| Source type | Starting SLA |
|---|---|
| Demo request, contact sales | 15 to 30 |
| Free trial sign-up with high fit | 60 |
| Webinar or event attendee | 240 |
| Content download | 480 |
