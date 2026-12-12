import io
import json
import os
import sys
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "live"))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import audit_speed_to_lead as a  # noqa: E402
import hubspot  # noqa: E402
import simulate  # noqa: E402

CFG = a.merge_config(json.load(open(os.path.join(HERE, "..", "live", "sla-config.json"))))


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHubSpot:
    """Records requests and replays canned pages."""

    def __init__(self, pages=None, fail_first=0):
        self.calls, self.pages, self.fail_first = [], list(pages or []), fail_first

    def __call__(self, req, timeout=30):
        self.calls.append((req.get_method(), req.full_url, req.data, dict(req.header_items())))
        if self.fail_first:
            self.fail_first -= 1
            raise urllib.error.HTTPError(req.full_url, 429, "slow down", {}, io.BytesIO(b"{}"))
        body = self.pages.pop(0) if self.pages else {}
        return FakeResp(json.dumps(body).encode())


def week_day(day):
    rows, as_of = simulate.snapshot(simulate.build_week(), day)
    s = a.audit(rows, dict(CFG, as_of=as_of), created_since=as_of[:10] + "T00:00:00+05:30")
    return s


class Story(unittest.TestCase):
    def test_incident_is_routing_lag(self):
        w = week_day(3)["by_source"]["webinar"]
        self.assertGreater(w["breach_rate"], 50)
        self.assertTrue(w["diagnosis"].startswith("routing lag"))

    def test_recovery_after_fix(self):
        for day in (5, 6, 7):
            w = week_day(day)["by_source"]["webinar"]
            self.assertLess(w["business_minutes"]["p90"], 60)
            self.assertFalse(w["diagnosis"].startswith("routing lag"))

    def test_normal_days_have_no_webinar_alert(self):
        alerts = week_day(1)["alerts"]
        self.assertNotIn(("source_sla_breach", "webinar"), {(x["type"], x.get("group")) for x in alerts})

    def test_each_day_alerts_only_its_planted_source(self):
        planted = {1: set(), 2: {"demo_request"}, 3: {"webinar"}, 4: {"webinar"},
                   5: set(), 6: {"contact_sales"}, 7: {"demo_request", "free_trial"}}
        for day, expected in planted.items():
            got = {x["group"] for x in week_day(day)["alerts"] if x["type"] == "source_sla_breach"}
            self.assertEqual(got, expected, f"day {day}")

    def test_demo_requests_wait_for_the_rep(self):
        g = week_day(2)["by_source"]["demo_request"]
        self.assertTrue(g["diagnosis"].startswith("rep lag"))
        self.assertLess(g["routing_lag"]["p90"], g["sla_minutes"])

    def test_contact_sales_forms_go_unanswered(self):
        g = week_day(6)["by_source"]["contact_sales"]
        self.assertGreaterEqual(g["untouched_overdue"], 4)

    def test_one_rep_queue_falls_behind(self):
        for day in range(1, 8):
            slow = [x["group"] for x in week_day(day)["alerts"] if x["type"] == "slow_owner"]
            self.assertEqual(slow, [simulate.SLOW_REP] if day == 7 else [], f"day {day}")

    def test_webinar_figures_are_unchanged(self):
        for day, expected in ((3, (214.8, 15.1, 94.1)), (4, (172.4, 49.3, 62.5))):
            w = week_day(day)["by_source"]["webinar"]
            self.assertEqual((w["routing_lag"]["p90"], w["rep_lag"]["p90"], w["breach_rate"]), expected)

    def test_snapshot_hides_the_future(self):
        rows, as_of = simulate.snapshot(simulate.build_week(), 2)
        self.assertTrue(all(r["created_at"] <= as_of for r in rows))
        self.assertTrue(all(not r["first_touch_at"] or r["first_touch_at"] <= as_of for r in rows))

    def test_replay_ignores_the_future(self):
        # all 7 days loaded (as HubSpot holds after day 7), audited as of day 1
        rows = simulate.build_week()
        _, as_of1 = simulate.snapshot(rows, 1)
        replay = a.audit(rows, dict(CFG, as_of=as_of1), created_since=as_of1[:10] + "T00:00:00+05:30")
        direct = week_day(1)
        self.assertEqual(replay["leads_analysed"], direct["leads_analysed"])
        self.assertEqual(replay["by_source"]["webinar"]["business_minutes"], direct["by_source"]["webinar"]["business_minutes"])

    def test_deterministic(self):
        self.assertEqual(simulate.build_week()[:5], simulate.build_week()[:5])


class Client(unittest.TestCase):
    def test_upsert_batches_and_auth_header(self):
        fake = FakeHubSpot()
        hs = hubspot.HubSpot(token="test-token", opener=fake, sleep=lambda s: None)
        rows, _ = simulate.snapshot(simulate.build_week(), 7)
        hs.upsert_leads(rows)
        self.assertEqual(len(fake.calls), (len(rows) + 99) // 100)
        method, url, data, headers = fake.calls[0]
        self.assertEqual(method, "POST")
        self.assertTrue(url.endswith("/crm/v3/objects/contacts/batch/upsert"))
        self.assertEqual(headers["Authorization"], "Bearer test-token")
        first = json.loads(data)["inputs"][0]
        self.assertEqual(first["idProperty"], "email")
        self.assertTrue(first["properties"]["stl_created_at"].isdigit())  # epoch ms

    def test_fetch_pages_and_round_trip(self):
        lead = simulate.build_week()[0]
        props = hubspot.to_hubspot(lead)
        fake = FakeHubSpot(pages=[
            {"results": [{"properties": props}, {"properties": {"email": "real@x.com"}}], "paging": {"next": {"after": "2"}}},
            {"results": [{"properties": props}]},
        ])
        rows = hubspot.HubSpot(token="t", opener=fake, sleep=lambda s: None).fetch_leads()
        self.assertEqual(len(rows), 2)  # contact without stl_lead_id is ignored
        tz = a.load_timezone("Asia/Kolkata")
        self.assertEqual(a.parse_ts(rows[0]["created_at"], tz), a.parse_ts(lead["created_at"], tz))
        self.assertIn("after=2", fake.calls[1][1])

    def test_retries_on_rate_limit(self):
        fake = FakeHubSpot(pages=[{"results": []}], fail_first=2)
        hubspot.HubSpot(token="t", opener=fake, sleep=lambda s: None).fetch_leads()
        self.assertEqual(len(fake.calls), 3)

    def test_ensure_properties_creates_missing(self):
        fake = FakeHubSpot(pages=[{"results": []}, {}, {"results": [{"name": "stl_lead_id"}]}] + [{}] * 6)
        created = hubspot.HubSpot(token="t", opener=fake, sleep=lambda s: None).ensure_properties()
        self.assertEqual(len(created), 6)
        self.assertNotIn("stl_lead_id", created)

    def test_needs_token(self):
        old = os.environ.pop("HUBSPOT_TOKEN", None)
        try:
            with self.assertRaises(hubspot.HubSpotError):
                hubspot.HubSpot()
        finally:
            if old:
                os.environ["HUBSPOT_TOKEN"] = old


if __name__ == "__main__":
    unittest.main()


class Publish(unittest.TestCase):
    def setUp(self):
        import tempfile
        import publish
        self.publish = publish
        self.tmp = tempfile.mkdtemp()
        rows, as_of = simulate.snapshot(simulate.build_week(), 3)
        s = a.audit(rows, dict(CFG, as_of=as_of), created_since=as_of[:10] + "T00:00:00+05:30")
        json.dump({k: v for k, v in s.items() if k != "alerts"}, open(os.path.join(self.tmp, "summary.json"), "w"))
        json.dump(s["alerts"], open(os.path.join(self.tmp, "alerts.json"), "w"))
        json.dump({"story_day": 3, "as_of": as_of}, open(os.path.join(self.tmp, "story.json"), "w"))

    def test_sheet_rows_shape(self):
        rows = self.publish.sheet_rows(self.publish.load(self.tmp), "2026-12-03T00:00:00+00:00")
        self.assertEqual(len(rows["daily_metrics"][0]), 14)
        web = [r for r in rows["daily_metrics"] if r[3] == "webinar"][0]
        self.assertEqual(web[1], 3)
        self.assertGreater(web[9], 50)
        self.assertTrue(any(r[4] == "source_sla_breach" and r[5] == "webinar" for r in rows["alerts"]))

    def test_slack_message(self):
        run = self.publish.load(self.tmp)
        msg = self.publish.slack_payload(run, "https://example.com/run")
        text = json.dumps(msg, ensure_ascii=False)
        self.assertIn("Needs attention", msg["text"])
        self.assertIn("Story day 3", msg["text"])
        for part in ("*Hits*", "*Do next*", "Webinar", "HubSpot"):
            self.assertIn(part, text)
        s = run["summary"]
        late = sum(g["breaches"] for g in s["by_source"].values())
        waiting = len(s["untouched_overdue"])
        self.assertIn(f"{late} answered late · {waiting} overdue with no reply", text)

    def test_slack_message_links_the_dashboard(self):
        run = self.publish.load(self.tmp)
        text = json.dumps(self.publish.slack_payload(run, ""), ensure_ascii=False)
        self.assertIn(self.publish.DASHBOARD_URL + "|Click to open the full dashboard", text)
        rate = run["summary"]["by_source"]["webinar"]["breach_rate"]
        self.assertIn(f"webinar {rate:.0f}%", text)

    def test_slack_message_when_nobody_replied(self):
        run = self.publish.load(self.tmp)
        rows, as_of = simulate.snapshot(simulate.build_week(), 6)
        run["summary"] = a.audit(rows, dict(CFG, as_of=as_of), created_since=as_of[:10] + "T00:00:00+05:30")
        run["alerts"] = run["summary"]["alerts"]
        text = json.dumps(self.publish.slack_payload(run, ""), ensure_ascii=False)
        self.assertIn("*Contact sales:* Nobody is replying", text)
        self.assertNotIn("rotate to owner", text)

    def test_slack_message_on_a_good_day(self):
        run = self.publish.load(self.tmp)
        run["alerts"], run["summary"]["untouched_overdue"] = [], []
        msg = self.publish.slack_payload(run, "")
        self.assertIn("On track", msg["text"])
        self.assertNotIn("Do next", json.dumps(msg))
