import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import audit_speed_to_lead as a  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
CFG = a.merge_config(
    {
        "timezone": "+05:30",
        "business_hours": {"start": "09:00", "end": "18:00"},
        "holidays": ["2026-11-24"],
        "sla_minutes": {"demo_request": 15, "default": 60},
        "as_of": "2026-11-30T12:00:00+05:30",
    }
)
CAL = a.Calendar.from_config(CFG)


def ist(*args):
    return datetime(*args, tzinfo=IST)


class BusinessMinutes(unittest.TestCase):
    def test_same_day(self):
        self.assertEqual(CAL.business_minutes(ist(2026, 11, 2, 10, 0), ist(2026, 11, 2, 10, 45)), 45)

    def test_friday_evening_to_monday_morning(self):
        # Fri 27 Nov 18:00 -> Mon 30 Nov 10:00 = 60 working minutes
        self.assertEqual(CAL.business_minutes(ist(2026, 11, 27, 18, 0), ist(2026, 11, 30, 10, 0)), 60)

    def test_overnight(self):
        # Mon 17:30 -> Tue 09:30 = 30 + 30
        self.assertEqual(CAL.business_minutes(ist(2026, 11, 2, 17, 30), ist(2026, 11, 3, 9, 30)), 60)

    def test_holiday_skipped(self):
        # Mon 23 Nov 17:00 -> Wed 25 Nov 10:00, Tue 24 is a holiday = 60 + 60
        self.assertEqual(CAL.business_minutes(ist(2026, 11, 23, 17, 0), ist(2026, 11, 25, 10, 0)), 120)

    def test_created_and_touched_out_of_hours(self):
        # Sat 10:00 -> Sun 20:00 = 0
        self.assertEqual(CAL.business_minutes(ist(2026, 11, 28, 10, 0), ist(2026, 11, 29, 20, 0)), 0)

    def test_negative_span(self):
        self.assertEqual(CAL.business_minutes(ist(2026, 11, 2, 11, 0), ist(2026, 11, 2, 10, 0)), 0)

    def test_utc_input_converted(self):
        start = datetime(2026, 11, 2, 4, 30, tzinfo=timezone.utc)  # 10:00 IST
        end = datetime(2026, 11, 2, 5, 0, tzinfo=timezone.utc)  # 10:30 IST
        self.assertEqual(CAL.business_minutes(start, end), 30)


class Parsing(unittest.TestCase):
    def test_formats(self):
        tz = CAL.tz
        self.assertEqual(a.parse_ts("2026-11-02 10:00:00", tz), ist(2026, 11, 2, 10, 0))
        self.assertEqual(a.parse_ts("2026-11-02T04:30:00Z", tz), ist(2026, 11, 2, 10, 0))
        self.assertEqual(a.parse_ts("2026-11-02T10:00:00+05:30", tz), ist(2026, 11, 2, 10, 0))
        self.assertEqual(a.parse_ts("02/11/2026 10:00", tz), ist(2026, 11, 2, 10, 0))
        self.assertIsNone(a.parse_ts("", tz))
        with self.assertRaises(ValueError):
            a.parse_ts("31/11/2026 25:61", tz)


class Percentiles(unittest.TestCase):
    def test_linear(self):
        self.assertEqual(a.percentile([1, 2, 3, 4], 50), 2.5)
        self.assertEqual(a.percentile([10], 90), 10)
        self.assertIsNone(a.percentile([], 50))


def row(lid, created, touched, routed="", owner="Ana", source="demo_request"):
    return {"lead_id": lid, "created_at": created, "routed_at": routed,
            "first_touch_at": touched, "owner": owner, "source": source, "segment": ""}


class Audit(unittest.TestCase):
    def test_breach_untouched_and_quality(self):
        rows = [
            row("A", "2026-11-02 10:00:00", "2026-11-02 10:10:00", "2026-11-02 10:01:00"),  # ok
            row("B", "2026-11-02 10:00:00", "2026-11-02 11:00:00", "2026-11-02 10:01:00"),  # breach
            row("C", "2026-11-27 10:00:00", ""),  # untouched, past SLA by as_of
            row("D", "2026-11-02 10:00:00", "2026-11-01 10:00:00"),  # touch before created
            row("E", "bad value", "2026-11-02 10:00:00"),  # unparseable
        ]
        s = a.audit(rows, CFG)
        self.assertEqual(s["leads_analysed"], 3)
        self.assertEqual(s["overall"]["breaches"], 1)
        self.assertEqual([x["lead_id"] for x in s["untouched_overdue"]], ["C"])
        self.assertIn("touch_before_created", s["data_quality"])
        self.assertIn("unparseable_timestamp", s["data_quality"])
        types = [al["type"] for al in s["alerts"]]
        self.assertIn("untouched_overdue", types)
        self.assertEqual(s["alerts"][0]["severity"], "high")  # high severity first
        self.assertEqual(s["alerts"][-1]["type"], "data_quality")

    def test_routing_lag_diagnosis(self):
        rows = [row(f"R{i}", "2026-11-02 09:00:00", "2026-11-02 13:05:00", "2026-11-02 13:00:00",
                    source="webinar") for i in range(5)]
        s = a.audit(rows, CFG)
        self.assertTrue(s["by_source"]["webinar"]["diagnosis"].startswith("routing lag dominates"))

    def test_slow_owner_is_compared_with_the_rest_of_the_team(self):
        # half the leads belong to the slow rep, so a team figure that includes them would hide the problem
        rows = [row(f"S{i}", "2026-11-02 09:00:00", "2026-11-02 14:00:00", "2026-11-02 09:00:00", owner="Sam")
                for i in range(10)]
        rows += [row(f"F{i}", "2026-11-02 09:00:00", "2026-11-02 09:20:00", "2026-11-02 09:00:00", owner="Fay")
                 for i in range(10)]
        s = a.audit(rows, CFG)
        self.assertEqual([al["group"] for al in s["alerts"] if al["type"] == "slow_owner"], ["Sam"])

    def test_hash_owners(self):
        rows = [row("A", "2026-11-02 10:00:00", "2026-11-02 10:10:00", owner="Priya Sharma")]
        s = a.audit(rows, CFG, hash_owners=True)
        owner = list(s["by_owner"])[0]
        self.assertTrue(owner.startswith("rep-"))
        self.assertNotIn("Priya", json.dumps(s))


class CLI(unittest.TestCase):
    def test_sample_end_to_end(self):
        sample = os.path.join(HERE, "..", "sample")
        with tempfile.TemporaryDirectory() as out:
            rc = a.main([os.path.join(sample, "leads.csv"), "--config",
                         os.path.join(sample, "sla-config.json"), "--out", out, "--quiet"])
            self.assertEqual(rc, 0)
            for name in ("report.md", "summary.json", "alerts.json"):
                self.assertTrue(os.path.exists(os.path.join(out, name)))
            alerts = json.load(open(os.path.join(out, "alerts.json")))
            kinds = {(al["type"], al.get("group")) for al in alerts}
            self.assertIn(("source_sla_breach", "webinar"), kinds)
            self.assertIn(("slow_owner", "Karan"), kinds)
            summary = json.load(open(os.path.join(out, "summary.json")))
            self.assertTrue(summary["by_source"]["webinar"]["diagnosis"].startswith("routing"))


if __name__ == "__main__":
    unittest.main()
