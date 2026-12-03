#!/usr/bin/env python3
"""Agent step: ask Claude to explain an audit and propose fixes.

Reads only the aggregated outputs (summary.json, alerts.json), never raw lead
rows. Uses the Anthropic Messages API through the standard library.

    ANTHROPIC_API_KEY=... python3 live/diagnose.py out/ > out/diagnosis.md

With no key set it writes a short note and exits 0, so the rest of the run
still completes.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")


def build_prompt(out_dir: str) -> tuple[str, str]:
    summary = json.load(open(os.path.join(out_dir, "summary.json")))
    alerts = json.load(open(os.path.join(out_dir, "alerts.json")))
    skill = open(os.path.join(ROOT, "SKILL.md")).read()
    playbook = open(os.path.join(ROOT, "references", "playbook.md")).read()
    # keep the prompt small: drop per-lead lists except IDs already in alerts
    slim = {k: v for k, v in summary.items() if k not in ("slowest_leads",)}
    system = (
        "You are a RevOps analyst running the speed-to-lead-sla-auditor skill. Follow the skill's "
        "instructions and playbook. Use only the numbers given; never invent figures. Write calm, specific, "
        "plain English for a sales leader. No preamble.\n\n<skill>\n" + skill + "\n</skill>\n\n<playbook>\n"
        + playbook + "\n</playbook>"
    )
    user = (
        "Here is today's audit. Write: (1) a two-sentence headline, (2) a bulleted list of the alerts that matter, "
        "each as '<alert> → <one concrete fix>', (3) one line on data quality. No tables and no headings; the text "
        "is posted to Slack. If 'window' says rows were left out by design, do not treat them as a data issue. "
        "If there are no alerts, say the day looks normal. Keep it under 160 words.\n\n"
        f"<summary>\n{json.dumps(slim, indent=1)}\n</summary>\n\n<alerts>\n{json.dumps(alerts, indent=1)}\n</alerts>"
    )
    return system, user


def call_claude(system: str, user: str, key: str) -> str:
    body = json.dumps({
        "model": MODEL,
        "max_tokens": 1200,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, method="POST", headers={
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read())
    return "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    out_dir = argv[0] if argv else "out"
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        print("_Diagnosis skipped: ANTHROPIC_API_KEY is not set._")
        return 0
    system, user = build_prompt(out_dir)
    print(call_claude(system, user, key).strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
