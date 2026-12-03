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
from datetime import datetime, timezone


def load(out_dir: str) -> dict:
    run = {
        "summary": json.load(open(os.path.join(out_dir, "summary.json"))),
        "alerts": json.load(open(os.path.join(out_dir, "alerts.json"))),
        "story": {},
        "diagnosis": "",
    }
    story_path = os.path.join(out_dir, "story.json")
    if os.path.exists(story_path):
        run["story"] = json.load(open(story_path))
    diag_path = os.path.join(out_dir, "diagnosis.md")
    if os.path.exists(diag_path):
        run["diagnosis"] = open(diag_path, encoding="utf-8").read().strip()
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


def slack_payload(run: dict, run_url: str) -> dict:
    s, story = run["summary"], run["story"]
    day = f"Story day {story['story_day']} · " if story.get("story_day") else ""
    o = s["overall"]
    high = [a for a in run["alerts"] if a["severity"] == "high"]
    medium = [a for a in run["alerts"] if a["severity"] == "medium"]
    icon = ":rotating_light:" if high else (":warning:" if medium else ":white_check_mark:")
    head = (f"{icon} *Speed-to-lead audit* · {day}{s['leads_analysed']} leads · "
            f"p90 {o['business_minutes']['p90']} business min · {o['breach_rate']}% past SLA")
    lines = [f"• *{a['severity'].upper()}* {a['message']}" for a in run["alerts"] if a["type"] != "data_quality"][:4]
    blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": head}}]
    if lines:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines)}})
    if run["diagnosis"] and not run["diagnosis"].startswith("_Diagnosis skipped"):
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "*Agent diagnosis*\n" + slackify(run["diagnosis"])[:2800]}})
    ctx = "Synthetic data · GTM Skills Lab"
    if run_url:
        ctx += f" · <{run_url}|Run log>"
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": ctx}]})
    return {"text": head, "blocks": blocks}


def slackify(md: str) -> str:
    """Light Markdown to Slack mrkdwn: **bold** -> *bold*, drop table rules and headings marks."""
    out, header_skipped = [], False
    for line in md.splitlines():
        stripped = line.strip()
        if stripped and set(stripped) <= set("|-: "):
            continue  # table rule
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if not header_skipped:
                header_skipped = True  # first table row is the header
                continue
            out.append("• " + " → ".join(c.replace("**", "*") for c in cells if c))
            continue
        line = line.replace("**", "*")
        if line.startswith("#"):
            line = "*" + line.lstrip("#").strip() + "*"
        out.append(line)
    return "\n".join(out)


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
