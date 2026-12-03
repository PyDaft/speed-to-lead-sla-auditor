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

    def test_snapshot_hides_the_future(self):
        rows, as_of = simulate.snapshot(simulate.build_week(), 2)
        self.assertTrue(all(r["created_at"] <= as_of for r in rows))
        self.assertTrue(all(not r["first_touch_at"] or r["first_touch_at"] <= as_of for r in rows))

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
