#!/usr/bin/env python3
"""Send an audit run to Slack and to the Google Sheet behind the Looker dashboard.

Standard library only. Each destination is optional: if its secret is not set,
that destination is skipped with a note.

    SLACK_WEBHOOK_URL=...       Slack incoming webhook for #revops-alerts
    SHEETS_WEBHOOK_URL=...      Apps Script web app URL (see live/apps_script.gs)
    SHEETS_WEBHOOK_SECRET=...   shared secret checked by the Apps Script

    python3 live/publish.py out/
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timezone


def load(out_dir: str) -> dict:
    run = {
        "summary": json.load(open(os.path.join(out_dir, "summary.json"))),
        "alerts": json.load(open(os.path.join(out_dir, "alerts.json"))),
        "story": {},
    }
    story_path = os.path.join(out_dir, "story.json")
    if os.path.exists(story_path):
        run["story"] = json.load(open(story_path))
    return run


def sheet_rows(run: dict, run_at: str) -> dict:
    s, story = run["summary"], run["story"]
    day, as_of = story.get("story_day", ""), story.get("as_of") or s.get("as_of") or ""
    daily = []
    for source, g in sorted(s["by_source"].items()):
        daily.append([
            run_at, day, as_of, source, g["leads"], g["touched"], g["sla_minutes"] or "",
            g["business_minutes"]["p50"] if g["business_minutes"]["p50"] is not None else "",
            g["business_minutes"]["p90"] if g["business_minutes"]["p90"] is not None else "",
            g["breach_rate"] if g["breach_rate"] is not None else "",
            g["routing_lag"]["p90"] if g["routing_lag"]["p90"] is not None else "",
            g["rep_lag"]["p90"] if g["rep_lag"]["p90"] is not None else "",
            g["untouched_overdue"], g["diagnosis"],
        ])
    alerts = [[run_at, day, as_of, a["severity"], a["type"], a.get("group", ""), a["leads_affected"], a["message"]]
              for a in run["alerts"]]
    return {"daily_metrics": daily, "alerts": alerts}


def label(source: str) -> str:
    return source.replace("_", " ").capitalize()


def next_step(diagnosis: str) -> str:
    """The fix and the place to make it, chosen from the engine's diagnosis."""
    if diagnosis.startswith("rep lag"):
        return "Notify the owner the moment a lead arrives. _HubSpot → Automation → Workflows → send notification_"
    fix = "Assign an owner as each lead arrives, not in batches. _HubSpot → Automation → Workflows → rotate to owner_"
    if diagnosis.startswith("mixed"):
        fix += " Then add an owner alert."
    return fix


DASHBOARD_URL = "https://datastudio.google.com/reporting/6a98a9e8-e1a9-4507-80dd-f3b86c13567b"


def dashboard_section(sources: dict) -> str:
    """The dashboard link and one line per chart.

    The first two lines describe the replayed story week, so they are fixed text.
    The last comes from this run.
    """
    ranked = sorted(((g["breach_rate"], name) for name, g in sources.items()
                     if g["breach_rate"] is not None), reverse=True)
    latest = ", ".join(f"{label(name).lower()} {rate:.0f}%" for rate, name in ranked)
    lines = [f":point_right: *<{DASHBOARD_URL}|Click to open the full dashboard>* — trends by day and source",
             "• *Where the wait was (replay):* on 9 Dec, webinar leads waited 215 min for an owner and 15 for the rep.",
             "• *Missed target (replay):* webinar 94% on 9 Dec, 0% from 11 Dec."]
    if latest:
        lines.append(f"• *Missed target by source, this run:* {latest}.")
    return "\n".join(lines)


def slack_payload(run: dict, run_url: str) -> dict:
    """A short message for a sales leader: what is working, what is not, what to do and where.

    Built only from the engine's numbers, so every count can be traced to the report.
    """
    s, story = run["summary"], run["story"]
    sources = s["by_source"]
    waiting = s.get("untouched_overdue", [])
    late = sum(g["breaches"] for g in sources.values())
    total = s["leads_analysed"]
    missed = [a for a in run["alerts"] if a["type"] == "source_sla_breach"]
    slow = [a for a in run["alerts"] if a["type"] == "slow_owner"]
    attention = bool(missed or slow or waiting)

    day = f" · Story day {story['story_day']}" if story.get("story_day") else ""
    status = ":red_circle: Needs attention" if attention else ":large_green_circle: On track"
    head = f"{status} · Speed-to-lead{day}"
    score = (f"*{total} leads:* {total - late - len(waiting)} on time or still within target · "
             f"{late} answered late · {len(waiting)} overdue with no reply")
    sections = [score]

    bad = {a["group"] for a in missed}
    hits = [f"{label(name)} {100 - g['breach_rate']:.0f}%" for name, g in sorted(sources.items())
            if name not in bad and g["breach_rate"] is not None and g["breach_rate"] < 20]
    if hits:
        sections.append(":white_check_mark: *Hits* (on time)\n" + " · ".join(hits))

    issues, actions = [], []
    if waiting:
        owners = Counter(x["owner"] for x in waiting)
        issues.append(f"• {len(waiting)} leads are past target and nobody has replied")
        ids = ", ".join(x["lead_id"] for x in waiting[:10]) + (" …" if len(waiting) > 10 else "")
        actions.append("*Reply to the overdue leads today* (" +
                       ", ".join(f"{o} {n}" for o, n in owners.most_common()) +
                       f"). _HubSpot → CRM → Contacts, filter STL lead ID_: {ids}")
    for a in missed:
        g = sources[a["group"]]
        route, rep = g["routing_lag"]["p90"], g["rep_lag"]["p90"]
        where = ""
        if route is not None and rep is not None:
            where = f" Slowest 10% wait {route:.0f} min for an owner, {rep:.0f} min for the rep."
        issues.append(f"• *{label(a['group'])}:* {a['leads_affected']} of {g['leads']} missed the "
                      f"{g['sla_minutes']:.0f}-minute target.{where}")
        if g["untouched_overdue"] > g["breaches"]:  # silence, not slowness: routing advice would be wrong
            step = ("Nobody is replying. Create a follow-up task when the form is submitted. "
                    "_HubSpot → Automation → Workflows → create task_")
        else:
            step = next_step(g["diagnosis"])
        actions.append(f"*{label(a['group'])}:* {step}")
    for a in slow:
        issues.append(f"• {a['group']}'s queue is more than twice as slow as the rest of the team's")
        actions.append(f"*Rebalance {a['group']}'s queue.* _HubSpot → Automation → Workflows → rotation_")
    if issues:
        sections.append(":warning: *Needs attention*\n" + "\n".join(issues))
        sections.append(":arrow_forward: *Do next*\n" +
                        "\n".join(f"{i}. {t}" for i, t in enumerate(actions, 1)))

    sections.append(dashboard_section(sources))

    blocks = [{"type": "header", "text": {"type": "plain_text", "text": head}}]
    blocks += [{"type": "section", "text": {"type": "mrkdwn", "text": t[:2900]}} for t in sections]
    ctx = "Synthetic data · GTM Skills Lab · times are business minutes"
    dq = sum(v["count"] for v in s.get("data_quality", {}).values())
    if dq:
        ctx += f" · {dq} rows had data problems"
    if run_url:
        ctx += f" · <{run_url}|Technical run log>"
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": ctx}]})
    return {"text": head, "blocks": blocks}


def post(url: str, payload: dict) -> str:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode(errors="replace")[:300]


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    out_dir = argv[0] if argv else "out"
    run = load(out_dir)
    run_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    run_url = os.environ.get("RUN_URL", "")
    status = 0

    slack = os.environ.get("SLACK_WEBHOOK_URL")
    if slack:
        try:
            print("slack:", post(slack, slack_payload(run, run_url)))
        except Exception as err:  # keep going to the Sheet
            print(f"::error::Slack post failed: {err}")
            status = 1
    else:
        print("slack: skipped (SLACK_WEBHOOK_URL not set)")

    sheets, secret = os.environ.get("SHEETS_WEBHOOK_URL"), os.environ.get("SHEETS_WEBHOOK_SECRET")
    if sheets and secret:
        try:
            reply = post(sheets, {"secret": secret, **sheet_rows(run, run_at)})
            print("sheets:", reply)
            if '"ok":false' in reply.replace(" ", ""):
                print("::error::Sheet rejected the rows (check SHEETS_WEBHOOK_SECRET)")
                status = 1
        except Exception as err:
            print(f"::error::Sheet post failed: {err}")
            status = 1
    else:
        print("sheets: skipped (SHEETS_WEBHOOK_URL or SHEETS_WEBHOOK_SECRET not set)")
    return status


if __name__ == "__main__":
    sys.exit(main())
