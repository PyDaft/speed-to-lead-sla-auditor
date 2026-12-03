# Validation summary

Method: the idea-validator framework in its multi-idea mode (RICE, an eight-dimension scorecard, a value vs effort quadrant and Kano), run once per skill. Scores are 1 to 10. Effort and Risk are costs, so higher means worse.

## Who the "user" is here

These skills have two audiences, and the scores keep them apart:

- **Practitioners** (RevOps, growth and GTM engineers) who would run the skill on their own exports.
- **Portfolio readers** (founders and GTM leaders deciding whether to hire me as a consultant) who judge the repo by reading it.

Reach and Impact are scored for practitioners. Revenue potential is scored as consulting credibility and leads for me.

## Ranked comparison

| Rank | Skill | RICE /10 | Classic RICE | Decision | One-line rationale |
|---|---|---|---|---|---|
| 1 | speed-to-lead-sla-auditor | 6.4 | 8,000 | GO | A familiar pain, no code-level alternative among published skills, about a day of work |
| 2 | account-identity-resolver | 6.1 | 4,000 | GO | Every RevOps team has duplicate accounts; less novel, because mature dedupe libraries exist |
| 3 | event-schema-drift | 5.7 | 3,750 | GO (strategic override) | Smaller audience and more effort, but the most distinctive build and core to the Telemetry Observer |

**Build order:** 1, then 3 (event-schema-drift), then 2. I moved event-schema-drift ahead of its rank on purpose: it is the clearest proof of technical depth and the first real module of the Telemetry Observer. If time runs out, account-identity-resolver rolls to tomorrow with the least loss.

## Scorecards

| Dimension | Speed-to-lead | Event schema drift | Account resolver |
|---|---|---|---|
| Problem severity | 6: slow follow-up costs meetings, but most teams have rough dashboards | 7: silent tracking breaks corrupt attribution and PQL routing for weeks | 6: duplicates split activity and inflate pipeline, with manual merge as the workaround |
| Reach | 7: every team with inbound leads | 5: product-led teams with event analytics | 7: every CRM older than a year |
| Impact | 5: sharpens a tracked metric | 6: protects activation and attribution metrics | 5: cleaner reporting and routing |
| Revenue potential (for me) | 5: opens a "speed-to-lead audit" consulting conversation | 6: signals data and engineering depth that few GTM consultants show | 5: a common RevOps cleanup engagement |
| Strategic fit | 8: tail-latency module of Bowtie | 9: first module of the Telemetry Observer | 7: identity stitching for both observers |
| Confidence (evidence) | 6: the pain is widely documented; published skills cover it only as advice | 5: commercial tools prove the need, but open-source demand is unproven | 5: demand is clear, but the open-source space is crowded |
| Effort | 3: about a day | 4: a day and a half, with schema inference | 3: about a day |
| Risk | 3: timezone and business-hours edge cases | 4: scope creep toward the full observer; realistic sample data | 4: false merges damage trust |
| **Overall** | **6.5** | **6.0** | **5.5** |
| Quadrant | Quick win | Quick win | Fill-in |
| Kano | Performance | Delighter | Basic expectation |

## RICE inputs

RICE /10 = (Reach × Impact × Confidence × (11 − Effort))^¼

- Speed-to-lead: (7 × 5 × 6 × 8)^¼ = 1,680^¼ = **6.4**
- Account resolver: (7 × 5 × 5 × 8)^¼ = 1,400^¼ = **6.1**
- Event schema drift: (5 × 6 × 5 × 7)^¼ = 1,050^¼ = **5.7**

Classic RICE uses assumed reach: people who would open the repo or post in one quarter. Effort is in person-months, where one day is about 0.05.

- Speed-to-lead: (500 × 1 × 80%) ÷ 0.05 = **8,000**
- Account resolver: (400 × 1 × 50%) ÷ 0.05 = **4,000**
- Event schema drift: (300 × 2 × 50%) ÷ 0.08 = **3,750**

## Why GO despite RICE below 7

The framework's rule of thumb asks for RICE of 7 or more and Confidence of 6 or more. I am overriding it because each skill is a cheap, reversible bet (a day of work each, with no cost of failure beyond that day), and each one is also a module I need for the larger observers anyway.

## The assumption that matters most

From my perspective, the real unknown is whether code-level skills earn more attention from GTM leaders than prose skills do. The cheapest test: publish skill 1 with a short LinkedIn post, then compare stars, forks and inbound messages after seven days against my earlier repos. Ten or more stars, or two or more inbound conversations, would confirm the direction for the larger observers.

## Pre-mortem (it is March 2027 and these skills went nowhere)

1. **Nobody runs them.** The sample report was not visible in the README. *Mitigation:* show a report excerpt and the diagram above the fold.
2. **They looked like toys.** The sample data was too clean. *Mitigation:* the synthetic data carries real-world mess: timezones, missing timestamps, mixed-case enums and duplicate domains.
3. **Scope crept.** Skill 2 grew into the full observer and never shipped. *Mitigation:* a fixed check list in the PRD; anything beyond it goes to the backlog.
4. **The story got lost.** Readers did not see how the three fit together. *Mitigation:* the root README leads with the two parent observers and maps each skill to them.
