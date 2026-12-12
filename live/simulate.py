#!/usr/bin/env python3
"""Simulate a week of inbound leads for the live case study.

The story (all data synthetic, seeded, repeatable):

    Day 1    normal day: every source routed in seconds, reps touch within SLA
    Day 2    demo requests get an owner at once, but reps reply hours later (rep lag)
    Day 3    a webinar runs; attendees arrive through a batch import every 4 hours
    Day 3-4  webinar leads wait hours before anyone owns them (routing lag)
    Day 5    routing switched to real time
    Day 5-7  webinar wait drops back under its 60-minute SLA
    Day 6    contact sales forms get no reply
    Day 7    one rep takes on extra leads and their queue falls behind

Business days only: day 1 is a Monday. Each run publishes the state of the
CRM as it would look at the end of the chosen day: leads created by then,
with routing and first touches only where they had happened by then.

    python3 live/simulate.py --day 3 --csv out/leads_day3.csv     # dry run, no CRM
    HUBSPOT_TOKEN=... python3 live/simulate.py --day 3 --push      # write to HubSpot

Run `--setup` once (with --push) to create the contact properties.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
from datetime import date, datetime, time, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

IST = timezone(timedelta(hours=5, minutes=30))
OPEN, CLOSE = time(9, 30), time(18, 30)
SOURCES = [("demo_request", 0.22), ("contact_sales", 0.13), ("free_trial", 0.35), ("content_download", 0.30)]
SEGMENTS = [("enterprise", 0.25), ("mid_market", 0.45), ("smb", 0.30)]
REPS = ["Ananya", "Rohit", "Meera", "Farah", "Vikram"]
TYPICAL_REP_LAG = {"demo_request": 4, "contact_sales": 8, "free_trial": 15, "webinar": 15, "content_download": 120}
WORDS = ["Amber", "Basalt", "Cinder", "Drift", "Elm", "Flint", "Glade", "Haze", "Isle", "Jade", "Kiln", "Loom",
         "Moss", "Nook", "Onyx", "Pike", "Quartz", "Reef", "Slate", "Thorn"]
NOUNS = ["Labs", "Systems", "Health", "Retail", "Logistics", "Finance", "Media", "Foods"]


def story_days(start: date) -> list[date]:
    days, d = [], start
    while len(days) < 7:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def pick(rng, pairs):
    r, acc = rng.random(), 0.0
    for name, w in pairs:
        acc += w
        if r <= acc:
            return name
    return pairs[-1][0]


def next_open(dt: datetime, days: list[date]) -> datetime:
    """Roll forward into business hours (weekends roll to the next business day)."""
    while True:
        if dt.weekday() < 5:
            o, c = dt.replace(hour=9, minute=30, second=0), dt.replace(hour=18, minute=30, second=0)
            if dt < o:
                return o
            if dt < c:
                return dt
        dt = (dt + timedelta(days=1)).replace(hour=9, minute=30, second=0)


SLOW_REP = "Vikram"


def plant_problems(leads: list[dict], days: list[date], seed: int) -> None:
    """Three more problems, on leads that already exist.

    Uses its own random stream, so the webinar numbers stay the same.
    """
    rng = random.Random(seed + 1)

    def on(day_no, source=None):
        return [x for x in leads if x["story_day"] == day_no and x["source"] != "webinar"
                and (source is None or x["source"] == source)]

    def reply_after(lead, low, high):
        routed = datetime.fromisoformat(lead["routed_at"])
        lead["first_touch_at"] = next_open(routed + timedelta(minutes=rng.randint(low, high)), days).isoformat()

    for lead in on(2, "demo_request"):
        reply_after(lead, 60, 180)

    forms = sorted(on(6, "contact_sales"), key=lambda x: x["created_at"])
    for lead in forms[:5]:  # the earliest, so they are well past target by 19:00
        lead["first_touch_at"] = ""

    queue = sorted((x for x in on(7) if x["source"] != "content_download"), key=lambda x: x["created_at"])[:12]
    for lead in queue:
        lead["owner"] = SLOW_REP
        reply_after(lead, 240, 420)


def build_week(seed: int = 2026, start: date = date(2026, 12, 7), fix_day: int = 5) -> list[dict]:
    rng = random.Random(seed)
    days = story_days(start)
    leads, n = [], 0

    def add(source, created, routed, day_no):
        nonlocal n
        n += 1
        segment = pick(rng, SEGMENTS)
        lag = rng.expovariate(1 / TYPICAL_REP_LAG[source]) * (0.8 if segment == "enterprise" else 1.0)
        touched = next_open(routed + timedelta(minutes=lag), days).replace(microsecond=0)
        never = day_no >= 3 and rng.random() < 0.01
        w = f"{rng.choice(WORDS)} {rng.choice(NOUNS)}"
        leads.append({
            "lead_id": f"L-{20000 + n}",
            "email": f"lead{20000 + n}@example.com",
            "firstname": "Synthetic",
            "lastname": f"Lead {20000 + n}",
            "company": w,
            "created_at": created.isoformat(),
            "routed_at": routed.isoformat(),
            "first_touch_at": "" if never else touched.isoformat(),
            "owner": rng.choice(REPS),
            "source": source,
            "segment": segment,
            "story_day": day_no,
        })

    for day_no, d in enumerate(days, start=1):
        # ordinary inbound across the day, with some arriving out of hours
        for _ in range(rng.randint(32, 40)):
            minute = rng.randint(7 * 60, 21 * 60)
            created = datetime.combine(d, time(minute // 60, minute % 60), tzinfo=IST)
            source = pick(rng, SOURCES)
            routed = next_open(created, days) + timedelta(seconds=rng.randint(5, 180))
            add(source, created, routed, day_no)

        # webinar on day 3 (attendees all day 3; follow-up registrations day 4 onwards)
        n_web = 34 if day_no == 3 else 8
        for _ in range(n_web):
            minute = rng.randint(11 * 60, 17 * 60) if day_no == 3 else rng.randint(9 * 60, 18 * 60)
            created = datetime.combine(d, time(minute // 60, minute % 60), tzinfo=IST)
            if day_no < fix_day and day_no >= 3:
                # batch import every 4 hours from 10:00; leads wait for the next batch
                batch = created.replace(minute=0, second=0)
                while batch.hour not in (10, 14, 18) or batch <= created:
                    batch += timedelta(hours=1)
                    if batch.hour > 18:
                        batch = next_open(batch.replace(hour=23), days).replace(hour=10, minute=0)
                routed = next_open(batch, days) + timedelta(minutes=rng.randint(5, 25))
            else:
                routed = next_open(created, days) + timedelta(seconds=rng.randint(5, 120))
            add("webinar", created, routed, day_no)
    plant_problems(leads, days, seed)
    return leads


def snapshot(leads: list[dict], day: int, start: date = date(2026, 12, 7)) -> tuple[list[dict], str]:
    """The CRM as of 19:00 IST on story day `day`."""
    d = story_days(start)[day - 1]
    as_of = datetime.combine(d, time(19, 0), tzinfo=IST)
    out = []
    for ld in leads:
        if datetime.fromisoformat(ld["created_at"]) > as_of:
            continue
        row = dict(ld)
        for key in ("routed_at", "first_touch_at"):
            if row[key] and datetime.fromisoformat(row[key]) > as_of:
                row[key] = ""
        out.append(row)
    return out, as_of.isoformat()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Simulate the speed-to-lead story week.")
    ap.add_argument("--day", type=int, choices=range(1, 8), required=True, help="story day 1 to 7")
    ap.add_argument("--csv", help="write the snapshot to this CSV (dry run)")
    ap.add_argument("--push", action="store_true", help="upsert the snapshot into HubSpot (needs HUBSPOT_TOKEN)")
    ap.add_argument("--setup", action="store_true", help="kept for compatibility; properties are always checked")
    ap.add_argument("--fix-day", type=int, default=5, help="story day routing becomes real time (default 5)")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--state", help="write {story_day, as_of, day_start} JSON here for the auditor")
    args = ap.parse_args(argv)

    leads = build_week(args.seed, fix_day=args.fix_day)
    rows, as_of = snapshot(leads, args.day)
    print(f"story day {args.day}: {len(rows)} leads visible as of {as_of}")

    if args.csv:
        os.makedirs(os.path.dirname(os.path.abspath(args.csv)), exist_ok=True)
        cols = ["lead_id", "created_at", "routed_at", "first_touch_at", "owner", "source", "segment"]
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {args.csv}")
    if args.push:
        from hubspot import HubSpot, HubSpotError
        try:
            hs = HubSpot()
            # idempotent: creates only missing fields, so it runs every time
            print("created properties:", hs.ensure_properties() or "none (already there)")
            print(f"upserted {hs.upsert_leads(rows)} contacts")
        except HubSpotError as err:
            print(f"::error::HubSpot: {err}")
            return 1
    state = {"story_day": args.day, "as_of": as_of, "day_start": as_of[:10] + "T00:00:00+05:30"}
    if args.state:
        os.makedirs(os.path.dirname(os.path.abspath(args.state)), exist_ok=True)
        json.dump(state, open(args.state, "w"))
    print(json.dumps(state))
    return 0


if __name__ == "__main__":
    sys.exit(main())
