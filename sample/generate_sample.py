#!/usr/bin/env python3
"""Generate the synthetic sample (leads.csv) used in the README and tests.

Deterministic (seeded). Every name and ID is invented. The data carries the
mess a real CRM export has, on purpose:

- webinar leads are routed in batches every few hours (routing lag)
- one rep (Karan) is consistently slow to touch (rep lag)
- a mix of timestamp styles: IST without offset, UTC with Z, explicit +05:30
- a public holiday (2026-11-24) and weekend arrivals
- a few leads never touched, a few with touch before creation,
  two unparseable timestamps and some missing owners
"""
import csv
import os
import random
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
random.seed(42)

SOURCES = [  # name, weight, segment mix
    ("demo_request", 0.25),
    ("contact_sales", 0.15),
    ("free_trial", 0.30),
    ("webinar", 0.20),
    ("content_download", 0.10),
]
OWNERS = ["Ananya", "Rohit", "Meera", "Karan", "Farah", "Vikram"]
SEGMENTS = [("enterprise", 0.3), ("mid_market", 0.45), ("smb", 0.25)]


def pick(pairs):
    r, acc = random.random(), 0.0
    for name, w in pairs:
        acc += w
        if r <= acc:
            return name
    return pairs[-1][0]


def next_business_moment(dt):
    """Roll a timestamp forward into the next 09:30-18:30 Mon-Fri window."""
    while True:
        if dt.weekday() < 5 and dt.date().isoformat() != "2026-11-24":
            open_ = dt.replace(hour=9, minute=30, second=0)
            close = dt.replace(hour=18, minute=30, second=0)
            if dt < open_:
                return open_
            if dt < close:
                return dt
        dt = (dt + timedelta(days=1)).replace(hour=9, minute=30, second=0)


def fmt(dt, style):
    if style == "ist_naive":
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    if style == "utc_z":
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return dt.isoformat(timespec="seconds")


def main(path):
    start = datetime(2026, 11, 2, 0, 0, tzinfo=IST)
    rows = []
    for i in range(1, 401):
        created = start + timedelta(minutes=random.randint(0, 27 * 24 * 60))
        # more leads in working hours
        if random.random() < 0.6:
            created = next_business_moment(created) + timedelta(minutes=random.randint(0, 300))
        source = pick(SOURCES)
        owner = random.choice(OWNERS)
        segment = pick(SEGMENTS)

        # routing lag
        if source == "webinar":
            # batch import every 4 hours of business time
            base = next_business_moment(created)
            routed = base + timedelta(minutes=random.randint(150, 420))
        else:
            routed = next_business_moment(created) + timedelta(seconds=random.randint(5, 240))
        routed = next_business_moment(routed)

        # rep lag (minutes)
        typical = {"demo_request": 8, "contact_sales": 15, "free_trial": 35,
                   "webinar": 25, "content_download": 200}[source]
        lag = random.expovariate(1 / typical)
        if owner == "Karan":
            lag *= 4.5
        if segment == "enterprise":
            lag *= 0.7
        touched = next_business_moment(routed + timedelta(minutes=lag))

        style = random.choice(["ist_naive", "ist_naive", "utc_z", "ist_offset"])
        row = {
            "lead_id": f"L-{10000 + i}",
            "created_at": fmt(created, style),
            "routed_at": fmt(routed, style),
            "first_touch_at": fmt(touched, style),
            "owner": owner,
            "source": source,
            "segment": segment,
        }
        rows.append(row)

    # seeded mess
    for idx in random.sample(range(400), 14):  # never touched
        rows[idx]["first_touch_at"] = ""
    for idx in random.sample(range(400), 3):  # touch logged before creation
        rows[idx]["first_touch_at"] = "2026-10-30 10:00:00"
    for idx in random.sample(range(400), 2):  # bad export values
        rows[idx]["created_at"] = "31/11/2026 25:61"
    for idx in random.sample(range(400), 6):  # no owner assigned
        rows[idx]["owner"] = ""
    for idx in random.sample(range(400), 20):  # routed_at not captured
        rows[idx]["routed_at"] = ""

    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} leads to {path}")


if __name__ == "__main__":
    main(os.path.join(os.path.dirname(os.path.abspath(__file__)), "leads.csv"))
