#!/usr/bin/env python3
"""speed-to-lead-sla-auditor

Measure how long inbound leads waited for a first human touch, in business
minutes, and split that wait into routing lag (created -> routed) and rep lag
(routed -> first touch). Standard library only.

Usage:
    python3 audit_speed_to_lead.py leads.csv --config sla-config.json --out out/

Writes report.md, summary.json and alerts.json to --out.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone, tzinfo

__version__ = "0.1.0"

DEFAULT_CONFIG = {
    "timezone": "UTC",
    "business_hours": {"start": "09:00", "end": "18:00"},
    "workdays": ["Mon", "Tue", "Wed", "Thu", "Fri"],
    "holidays": [],
    "sla_minutes": {"default": 60},
    "as_of": None,
    "columns": {
        "lead_id": "lead_id",
        "created_at": "created_at",
        "routed_at": "routed_at",
        "first_touch_at": "first_touch_at",
        "owner": "owner",
        "source": "source",
        "segment": "segment",
    },
}

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
OFFSET_RE = re.compile(r"^(?:UTC)?([+-])(\d{2}):?(\d{2})$")
TS_FORMATS = (
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M%z",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d %H:%M:%S%z",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
)


# --------------------------------------------------------------------------- #
# Time handling
# --------------------------------------------------------------------------- #
def load_timezone(name: str) -> tzinfo:
    """Accept an IANA name (Asia/Kolkata) or a fixed offset (+05:30)."""
    if name in ("UTC", "Z", "utc"):
        return timezone.utc
    m = OFFSET_RE.match(name.strip())
    if m:
        sign = 1 if m.group(1) == "+" else -1
        return timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3))))
    try:
        from zoneinfo import ZoneInfo  # Python 3.9+

        return ZoneInfo(name)
    except Exception as exc:  # pragma: no cover - depends on host tzdata
        raise SystemExit(
            f"Could not load timezone {name!r} ({exc}). "
            "Use a fixed offset such as '+05:30' instead."
        )


def parse_ts(value: str | None, tz: tzinfo) -> datetime | None:
    """Parse a timestamp into an aware datetime in `tz`.

    Values without an offset are assumed to already be in `tz`.
    Returns None for blanks. Raises ValueError for unparseable text.
    """
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:  # ISO 8601 in all its forms (fractions, offsets, Z) on Python 3.11+
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.replace(tzinfo=tz) if dt.tzinfo is None else dt.astimezone(tz)
    except ValueError:
        pass
    text = text.replace("Z", "+0000") if text.endswith("Z") else text
    # Python's %z wants +0530, not +05:30, before 3.7 style; normalise.
    text = re.sub(r"([+-]\d{2}):(\d{2})$", r"\1\2", text)
    for fmt in TS_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
        except ValueError:
            continue
        if dt.tzinfo is None:
            return dt.replace(tzinfo=tz)
        return dt.astimezone(tz)
    raise ValueError(f"unparseable timestamp: {value!r}")


@dataclass
class Calendar:
    tz: tzinfo
    start: time
    end: time
    workdays: set[int]
    holidays: set[date] = field(default_factory=set)

    @classmethod
    def from_config(cls, cfg: dict) -> "Calendar":
        bh = cfg["business_hours"]
        return cls(
            tz=load_timezone(cfg["timezone"]),
            start=time.fromisoformat(bh["start"]),
            end=time.fromisoformat(bh["end"]),
            workdays={DAY_NAMES.index(d[:3].title()) for d in cfg["workdays"]},
            holidays={date.fromisoformat(h) for h in cfg.get("holidays", [])},
        )

    def is_working_day(self, d: date) -> bool:
        return d.weekday() in self.workdays and d not in self.holidays

    def is_business_time(self, dt: datetime) -> bool:
        local = dt.astimezone(self.tz)
        return self.is_working_day(local.date()) and self.start <= local.time() < self.end

    def business_minutes(self, a: datetime, b: datetime) -> float:
        """Working minutes between a and b. Negative spans return 0."""
        if b <= a:
            return 0.0
        a, b = a.astimezone(self.tz), b.astimezone(self.tz)
        total = 0.0
        day = a.date()
        while day <= b.date():
            if self.is_working_day(day):
                open_dt = datetime.combine(day, self.start, tzinfo=self.tz)
                close_dt = datetime.combine(day, self.end, tzinfo=self.tz)
                lo, hi = max(a, open_dt), min(b, close_dt)
                if hi > lo:
                    total += (hi - lo).total_seconds() / 60.0
            day += timedelta(days=1)
        return total


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def percentile(values: list[float], p: float) -> float | None:
    """Linear-interpolated percentile (same method as numpy's default)."""
    if not values:
        return None
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def dist(values: list[float]) -> dict:
    return {
        "n": len(values),
        "p50": rnd(percentile(values, 50)),
        "p90": rnd(percentile(values, 90)),
        "p99": rnd(percentile(values, 99)),
    }


def rnd(x: float | None, nd: int = 1) -> float | None:
    return None if x is None else round(x, nd)


# --------------------------------------------------------------------------- #
# Core audit
# --------------------------------------------------------------------------- #
@dataclass
class Lead:
    lead_id: str
    source: str
    owner: str
    segment: str
    created: datetime
    routed: datetime | None
    touched: datetime | None
    sla: float
    after_hours: bool
    biz_wait: float | None = None  # business minutes created -> first touch
    cal_wait: float | None = None  # calendar minutes created -> first touch
    routing_lag: float | None = None
    rep_lag: float | None = None
    breached: bool = False
    untouched_overdue: bool = False


def merge_config(user_cfg: dict) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    for key, val in user_cfg.items():
        if isinstance(val, dict) and isinstance(cfg.get(key), dict):
            cfg[key].update(val)
        else:
            cfg[key] = val
    return cfg


def short_hash(text: str) -> str:
    return "rep-" + hashlib.sha256(text.encode()).hexdigest()[:6]


def audit(rows: list[dict], cfg: dict, hash_owners: bool = False, created_since: str | None = None) -> dict:
    cal = Calendar.from_config(cfg)
    since = parse_ts(created_since, cal.tz) if created_since else None
    cutoff = parse_ts(cfg["as_of"], cal.tz) if cfg.get("as_of") else None  # replay: ignore the future
    cols = cfg["columns"]
    slas = cfg["sla_minutes"]
    issues: dict[str, list[str]] = defaultdict(list)
    leads: list[Lead] = []
    latest_seen: datetime | None = None
    outside_window = 0

    for i, row in enumerate(rows, start=2):  # row 1 is the CSV header
        lid = (row.get(cols["lead_id"]) or f"row{i}").strip()
        try:
            created = parse_ts(row.get(cols["created_at"]), cal.tz)
            routed = parse_ts(row.get(cols["routed_at"]), cal.tz) if cols["routed_at"] in row else None
            touched = parse_ts(row.get(cols["first_touch_at"]), cal.tz)
        except ValueError:
            issues["unparseable_timestamp"].append(lid)
            continue
        if created is None:
            issues["missing_created_at"].append(lid)
            continue
        if since is not None and created < since:
            outside_window += 1
            continue
        if cutoff is not None and created > cutoff:
            outside_window += 1
            continue
        if cutoff is not None:
            routed = routed if routed is not None and routed <= cutoff else None
            touched = touched if touched is not None and touched <= cutoff else None
        if touched is not None and touched < created:
            issues["touch_before_created"].append(lid)
            continue
        if cols["routed_at"] in row and routed is None and touched is not None:
            issues["missing_routed_at"].append(lid)
        if routed is not None and routed < created:
            issues["routed_before_created"].append(lid)
            routed = None
        if routed is not None and touched is not None and touched < routed:
            issues["touch_before_routed"].append(lid)
            routed = None

        source = (row.get(cols["source"]) or "unknown").strip().lower() or "unknown"
        owner = (row.get(cols["owner"]) or "").strip()
        if not owner:
            issues["missing_owner"].append(lid)
            owner = "unassigned"
        elif hash_owners:
            owner = short_hash(owner)
        segment = (row.get(cols["segment"]) or "").strip() or "all"

        for ts in (created, routed, touched):
            if ts is not None and (latest_seen is None or ts > latest_seen):
                latest_seen = ts

        leads.append(
            Lead(
                lead_id=lid,
                source=source,
                owner=owner,
                segment=segment,
                created=created,
                routed=routed,
                touched=touched,
                sla=float(slas.get(source, slas.get("default", 60))),
                after_hours=not cal.is_business_time(created),
            )
        )

    as_of = parse_ts(cfg["as_of"], cal.tz) if cfg.get("as_of") else latest_seen

    for ld in leads:
        if ld.touched is not None:
            ld.biz_wait = cal.business_minutes(ld.created, ld.touched)
            ld.cal_wait = (ld.touched - ld.created).total_seconds() / 60.0
            ld.breached = ld.biz_wait > ld.sla
            if ld.routed is not None:
                ld.routing_lag = cal.business_minutes(ld.created, ld.routed)
                ld.rep_lag = cal.business_minutes(ld.routed, ld.touched)
        elif as_of is not None:
            waited = cal.business_minutes(ld.created, as_of)
            ld.untouched_overdue = waited > ld.sla
            ld.biz_wait = None

    summary = build_summary(leads, issues, cfg, as_of, len(rows))
    summary["window"] = {
        "created_since": since.isoformat() if since else None,
        "rows_outside_window": outside_window,
        "note": "Leads created before created_since are left out on purpose, not data-quality issues." if since else None,
    }
    return summary


def group_stats(leads: list[Lead], key) -> dict:
    groups: dict[str, list[Lead]] = defaultdict(list)
    for ld in leads:
        groups[key(ld)].append(ld)
    out = {}
    for name, items in sorted(groups.items()):
        touched = [x for x in items if x.biz_wait is not None]
        routing = [x.routing_lag for x in touched if x.routing_lag is not None]
        rep = [x.rep_lag for x in touched if x.rep_lag is not None]
        breaches = sum(1 for x in touched if x.breached)
        untouched = sum(1 for x in items if x.touched is None)
        overdue = sum(1 for x in items if x.untouched_overdue)
        entry = {
            "leads": len(items),
            "touched": len(touched),
            "untouched": untouched,
            "untouched_overdue": overdue,
            "sla_minutes": items[0].sla if len({x.sla for x in items}) == 1 else None,
            "business_minutes": dist([x.biz_wait for x in touched]),
            "calendar_hours": dist([x.cal_wait / 60.0 for x in touched]),
            "breaches": breaches,
            "breach_rate": rnd(100.0 * (breaches + overdue) / len(items), 1) if items else None,
            "routing_lag": dist(routing),
            "rep_lag": dist(rep),
            "after_hours_share": rnd(100.0 * sum(x.after_hours for x in items) / len(items), 1),
        }
        entry["diagnosis"] = diagnose(entry)
        out[name] = entry
    return out


def diagnose(entry: dict) -> str:
    r, p = entry["routing_lag"]["p90"], entry["rep_lag"]["p90"]
    if r is None or p is None:
        return "no routed_at timestamps: cannot split routing lag from rep lag"
    if r == 0 and p == 0:
        return "no measurable lag"
    if max(r, p) > 0 and abs(r - p) / max(r, p) < 0.2:
        return "mixed: routing and rep lag are similar (fix both)"
    if r > p:
        return "routing lag dominates (fix assignment rules, queues or batch imports)"
    return "rep lag dominates (fix alerts, coverage or rep capacity)"


def build_summary(leads, issues, cfg, as_of, rows_read) -> dict:
    touched = [x for x in leads if x.biz_wait is not None]
    overall = group_stats(leads, lambda _: "all")["all"] if leads else {}
    by_source = group_stats(leads, lambda x: x.source)
    by_owner = group_stats(leads, lambda x: x.owner)
    for name, g in by_owner.items():
        # the owner's own leads are left out, so a large slow queue cannot raise the bar it is judged against
        rest = [x.rep_lag for x in touched if x.owner != name and x.rep_lag is not None]
        g["rest_of_team_rep_p90"] = rnd(percentile(rest, 90))
    by_segment = group_stats(leads, lambda x: x.segment)

    slowest = sorted(touched, key=lambda x: x.biz_wait, reverse=True)[:10]
    overdue = sorted(
        (x for x in leads if x.untouched_overdue), key=lambda x: x.created
    )

    summary = {
        "tool": "speed-to-lead-sla-auditor",
        "version": __version__,
        "as_of": as_of.isoformat() if as_of else None,
        "config": {
            "timezone": cfg["timezone"],
            "business_hours": cfg["business_hours"],
            "workdays": cfg["workdays"],
            "holidays": cfg.get("holidays", []),
            "sla_minutes": cfg["sla_minutes"],
        },
        "rows_read": rows_read,
        "leads_analysed": len(leads),
        "data_quality": {k: {"count": len(v), "lead_ids": v[:20]} for k, v in sorted(issues.items())},
        "overall": overall,
        "by_source": by_source,
        "by_owner": by_owner,
        "by_segment": by_segment if len(by_segment) > 1 else {},
        "slowest_leads": [
            {
                "lead_id": x.lead_id,
                "source": x.source,
                "owner": x.owner,
                "business_minutes": rnd(x.biz_wait),
                "calendar_hours": rnd(x.cal_wait / 60.0),
                "sla_minutes": x.sla,
            }
            for x in slowest
        ],
        "untouched_overdue": [
            {"lead_id": x.lead_id, "source": x.source, "owner": x.owner, "created_at": x.created.isoformat()}
            for x in overdue
        ],
    }
    summary["alerts"] = build_alerts(summary)
    return summary


def build_alerts(s: dict) -> list[dict]:
    alerts = []
    if s["untouched_overdue"]:
        alerts.append(
            {
                "severity": "high",
                "type": "untouched_overdue",
                "leads_affected": len(s["untouched_overdue"]),
                "message": f"{len(s['untouched_overdue'])} leads have no first touch and are past their SLA.",
                "lead_ids": [x["lead_id"] for x in s["untouched_overdue"]][:25],
            }
        )
    for name, g in s["by_source"].items():
        affected = g["breaches"] + g["untouched_overdue"]
        # avoid alerting on tiny samples ("1 of 4 missed"): need 3+ affected leads
        if affected >= 3 and g["breach_rate"] and g["breach_rate"] >= 20:
            alerts.append(
                {
                    "severity": "high" if g["breach_rate"] >= 40 else "medium",
                    "type": "source_sla_breach",
                    "group": name,
                    "leads_affected": affected,
                    "message": (
                        f"Source '{name}': {g['breach_rate']}% of leads missed the "
                        f"{g['sla_minutes']:.0f}-minute SLA (p90 {g['business_minutes']['p90']} business min). "
                        f"Diagnosis: {g['diagnosis']}."
                    ),
                }
            )
    for name, g in s["by_owner"].items():
        p90, rest_p90 = g["rep_lag"]["p90"], g["rest_of_team_rep_p90"]
        affected = g["breaches"] + g["untouched_overdue"]
        if rest_p90 and p90 and g["touched"] >= 10 and affected >= 3 and p90 > 2 * rest_p90:
            alerts.append(
                {
                    "severity": "medium",
                    "type": "slow_owner",
                    "group": name,
                    "leads_affected": affected,
                    "message": (
                        f"Owner '{name}': rep-lag p90 is {p90} business min, more than twice "
                        f"the rest of the team's p90 of {rest_p90}."
                    ),
                }
            )
    dq = sum(v["count"] for v in s["data_quality"].values())
    if dq:
        alerts.append(
            {
                "severity": "low",
                "type": "data_quality",
                "leads_affected": dq,
                "message": "Rows excluded or adjusted: "
                + ", ".join(f"{k} ({v['count']})" for k, v in s["data_quality"].items())
                + ".",
            }
        )
    order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: (order[a["severity"]], -a["leads_affected"]))
    return alerts


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def fmt(x) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, (int, float)):
        return f"{x:,.0f}" if x >= 100 or float(x).is_integer() else f"{x:.1f}"
    return str(x)


def render_report(s: dict) -> str:
    o = s["overall"]
    win = s.get("window") or {}
    lines = [
        "# Speed-to-lead SLA audit",
        "",
        f"As of **{s['as_of']}** · timezone `{s['config']['timezone']}` · business hours "
        f"{s['config']['business_hours']['start']} to {s['config']['business_hours']['end']}, "
        f"{', '.join(s['config']['workdays'])}",
        "",
        "## Headline",
        "",
        f"- **{s['leads_analysed']}** leads analysed ({s['rows_read']} rows read"
        + (f"; {win['rows_outside_window']} created before {win['created_since']} left out by design" if win.get("created_since") else "")
        + ")",
        f"- Median wait **{fmt(o['business_minutes']['p50'])} business minutes**; "
        f"p90 **{fmt(o['business_minutes']['p90'])}**; p99 **{fmt(o['business_minutes']['p99'])}**",
        f"- In calendar time the p90 buyer waited **{fmt(o['calendar_hours']['p90'])} hours**",
        f"- **{o['breach_rate']}%** of leads missed their SLA, including "
        f"**{o['untouched_overdue']}** still untouched past SLA",
        f"- **{o['after_hours_share']}%** of leads arrived outside business hours",
        f"- Overall diagnosis: **{o['diagnosis']}**",
        "",
        "## Alerts",
        "",
    ]
    if not s["alerts"]:
        lines.append("No alerts. Every source met its SLA.")
    for a in s["alerts"]:
        lines.append(f"- **{a['severity'].upper()}** · {a['message']}")
    lines += [
        "",
        "## By source",
        "",
        "| Source | Leads | SLA (min) | p50 | p90 | Breach % | Routing p90 | Rep p90 | Diagnosis |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name, g in sorted(s["by_source"].items(), key=lambda kv: -(kv[1]["breach_rate"] or 0)):
        lines.append(
            f"| {name} | {g['leads']} | {fmt(g['sla_minutes'])} | {fmt(g['business_minutes']['p50'])} | "
            f"{fmt(g['business_minutes']['p90'])} | {g['breach_rate']} | {fmt(g['routing_lag']['p90'])} | "
            f"{fmt(g['rep_lag']['p90'])} | {g['diagnosis'].split(' (')[0]} |"
        )
    lines += [
        "",
        "## By owner",
        "",
        "| Owner | Leads | p50 | p90 | Rep-lag p90 | Breach % | Untouched past SLA |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, g in sorted(s["by_owner"].items(), key=lambda kv: -(kv[1]["rep_lag"]["p90"] or 0)):
        lines.append(
            f"| {name} | {g['leads']} | {fmt(g['business_minutes']['p50'])} | {fmt(g['business_minutes']['p90'])} | "
            f"{fmt(g['rep_lag']['p90'])} | {g['breach_rate']} | {g['untouched_overdue']} |"
        )
    if s["by_segment"]:
        lines += ["", "## By segment", "", "| Segment | Leads | p50 | p90 | Breach % |", "|---|---:|---:|---:|---:|"]
        for name, g in s["by_segment"].items():
            lines.append(
                f"| {name} | {g['leads']} | {fmt(g['business_minutes']['p50'])} | "
                f"{fmt(g['business_minutes']['p90'])} | {g['breach_rate']} |"
            )
    lines += [
        "",
        "## Ten slowest touched leads",
        "",
        "| Lead | Source | Owner | Business min | Calendar hours | SLA |",
        "|---|---|---|---:|---:|---:|",
    ]
    for x in s["slowest_leads"]:
        lines.append(
            f"| {x['lead_id']} | {x['source']} | {x['owner']} | {fmt(x['business_minutes'])} | "
            f"{x['calendar_hours']} | {x['sla_minutes']:.0f} |"
        )
    lines += ["", "## Data quality", ""]
    if not s["data_quality"]:
        lines.append("No issues found.")
    for k, v in s["data_quality"].items():
        lines.append(f"- `{k}`: {v['count']} ({', '.join(v['lead_ids'][:8])})")
    lines += [
        "",
        "---",
        "Business minutes count only working time. Percentiles exclude untouched leads; "
        "breach % counts touched breaches plus untouched leads past SLA. "
        f"Generated by speed-to-lead-sla-auditor v{s['version']}.",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Audit speed-to-lead against business-hours SLAs.")
    ap.add_argument("leads_csv", nargs="?", help="CSV export with one row per lead (not needed with --source hubspot)")
    ap.add_argument("--config", help="sla-config.json (timezone, hours, SLAs, column map)")
    ap.add_argument("--out", default="out", help="output folder (default: out)")
    ap.add_argument("--hash-owners", action="store_true", help="replace owner names with stable hashes")
    ap.add_argument("--as-of", help="judge untouched leads as of this ISO time (overrides config)")
    ap.add_argument("--created-since", help="only audit leads created at or after this ISO time")
    ap.add_argument("--source", choices=["csv", "hubspot"], default="csv",
                    help="read leads from a CSV export (default) or live from HubSpot (needs HUBSPOT_TOKEN)")
    ap.add_argument("--quiet", action="store_true", help="do not print the headline")
    args = ap.parse_args(argv)

    user_cfg = {}
    if args.config:
        with open(args.config, encoding="utf-8") as fh:
            user_cfg = json.load(fh)
    cfg = merge_config(user_cfg)
    if args.as_of:
        cfg["as_of"] = args.as_of

    if args.source == "hubspot":
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "live"))
        from hubspot import HubSpot  # standard library client, reads HUBSPOT_TOKEN

        rows = HubSpot().fetch_leads()
        cfg["columns"] = dict(DEFAULT_CONFIG["columns"])  # the client returns standard names
    else:
        if not args.leads_csv:
            print("Give a CSV path, or use --source hubspot.", file=sys.stderr)
            return 2
        with open(args.leads_csv, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
    if not rows:
        print("No leads found.", file=sys.stderr)
        return 2
    missing = [c for c in ("lead_id", "created_at", "first_touch_at") if cfg["columns"][c] not in rows[0]]
    if missing:
        print(f"Missing required columns: {missing}. Map them under 'columns' in the config.", file=sys.stderr)
        return 2

    summary = audit(rows, cfg, hash_owners=args.hash_owners, created_since=args.created_since)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump({k: v for k, v in summary.items() if k != "alerts"}, fh, indent=2)
    with open(os.path.join(args.out, "alerts.json"), "w", encoding="utf-8") as fh:
        json.dump(summary["alerts"], fh, indent=2)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(render_report(summary))

    if not args.quiet:
        o = summary["overall"]
        print(
            f"{summary['leads_analysed']} leads · p50 {o['business_minutes']['p50']} / "
            f"p90 {o['business_minutes']['p90']} business min · breach {o['breach_rate']}% · "
            f"{len(summary['alerts'])} alerts -> {args.out}/report.md"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
