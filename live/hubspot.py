"""Minimal HubSpot CRM client for the live case study. Standard library only.

Reads the access token from the HUBSPOT_TOKEN environment variable. The token
belongs to a static-auth app installed in a HubSpot developer test account.
Never pass the token on the command line or write it to a file.

Contact properties used (all created by `ensure_properties`):

    stl_lead_id          string    synthetic lead ID, e.g. L-20001
    stl_created_at       datetime  when the lead raised a hand
    stl_routed_at        datetime  when an owner was assigned
    stl_first_touch_at   datetime  first human touch
    stl_rep              string    rep name (synthetic; avoids needing HubSpot users)
    stl_source           string    demo_request, contact_sales, free_trial, webinar, content_download
    stl_segment          string    enterprise, mid_market, smb
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API = "https://api.hubapi.com"
GROUP = {"name": "speed_to_lead_lab", "label": "Speed-to-lead lab (synthetic)"}
PROPERTIES = [
    ("stl_lead_id", "STL lead ID", "string", "text"),
    ("stl_created_at", "STL lead created at", "datetime", "date"),
    ("stl_routed_at", "STL lead routed at", "datetime", "date"),
    ("stl_first_touch_at", "STL first touch at", "datetime", "date"),
    ("stl_rep", "STL rep", "string", "text"),
    ("stl_source", "STL lead source", "string", "text"),
    ("stl_segment", "STL segment", "string", "text"),
]
DATETIME_PROPS = {"stl_created_at", "stl_routed_at", "stl_first_touch_at"}


class HubSpotError(RuntimeError):
    pass


class HubSpot:
    def __init__(self, token: str | None = None, opener=None, sleep=time.sleep):
        self.token = token or os.environ.get("HUBSPOT_TOKEN")
        if not self.token:
            raise HubSpotError("Set HUBSPOT_TOKEN in the environment (never on the command line).")
        self._open = opener or urllib.request.urlopen
        self._sleep = sleep

    # -- transport ---------------------------------------------------------- #
    def request(self, method: str, path: str, body=None, query=None, retries: int = 4):
        url = API + path + ("?" + urllib.parse.urlencode(query, doseq=True) if query else "")
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(retries + 1):
            req = urllib.request.Request(url, data=data, method=method, headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            })
            try:
                with self._open(req, timeout=30) as resp:
                    raw = resp.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as err:
                if err.code in (429, 502, 503, 504) and attempt < retries:
                    self._sleep(2 ** attempt)
                    continue
                detail = err.read().decode(errors="replace")[:500]
                raise HubSpotError(f"{method} {path} -> HTTP {err.code}: {detail}") from None
        raise HubSpotError(f"{method} {path}: retries exhausted")

    # -- schema ------------------------------------------------------------- #
    def ensure_properties(self) -> list[str]:
        """Create the property group and properties if missing. Returns names created."""
        groups = self.request("GET", "/crm/v3/properties/contacts/groups").get("results", [])
        if GROUP["name"] not in {g["name"] for g in groups}:
            self.request("POST", "/crm/v3/properties/contacts/groups", GROUP)
        existing = {p["name"] for p in self.request("GET", "/crm/v3/properties/contacts").get("results", [])}
        created = []
        for name, label, ptype, field in PROPERTIES:
            if name in existing:
                continue
            try:
                self.request("POST", "/crm/v3/properties/contacts", {
                    "name": name, "label": label, "type": ptype, "fieldType": field, "groupName": GROUP["name"],
                })
            except HubSpotError as err:
                if "already exists" in str(err) or "409" in str(err):
                    continue
                raise HubSpotError(f"could not create property {name}: {err}") from None
            created.append(name)
        return created

    # -- write -------------------------------------------------------------- #
    def upsert_leads(self, leads: list[dict]) -> int:
        """Create or update contacts by email, 100 per call."""
        n = 0
        for i in range(0, len(leads), 100):
            inputs = [{"idProperty": "email", "id": ld["email"], "properties": to_hubspot(ld)}
                      for ld in leads[i:i + 100]]
            self.request("POST", "/crm/v3/objects/contacts/batch/upsert", {"inputs": inputs})
            n += len(inputs)
        return n

    # -- read --------------------------------------------------------------- #
    def fetch_leads(self) -> list[dict]:
        """All contacts that carry stl_lead_id, as rows the auditor understands."""
        props = ["email"] + [p[0] for p in PROPERTIES]
        rows, after = [], None
        while True:
            query = {"limit": 100, "properties": props, "archived": "false"}
            if after:
                query["after"] = after
            page = self.request("GET", "/crm/v3/objects/contacts", query=query)
            for item in page.get("results", []):
                row = from_hubspot(item.get("properties", {}))
                if row:
                    rows.append(row)
            after = page.get("paging", {}).get("next", {}).get("after")
            if not after:
                return rows


def _to_ms(iso: str | None) -> str:
    if not iso:
        return ""
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return str(int(dt.timestamp() * 1000))


def _from_value(v: str | None) -> str:
    """HubSpot returns datetimes as ISO strings or epoch ms; normalise to ISO UTC."""
    if not v:
        return ""
    if v.isdigit():
        return datetime.fromtimestamp(int(v) / 1000, tz=timezone.utc).isoformat()
    return v


def to_hubspot(lead: dict) -> dict:
    return {
        "email": lead["email"],
        "firstname": lead.get("firstname", ""),
        "lastname": lead.get("lastname", ""),
        "company": lead.get("company", ""),
        "stl_lead_id": lead["lead_id"],
        "stl_created_at": _to_ms(lead["created_at"]),
        "stl_routed_at": _to_ms(lead.get("routed_at")),
        "stl_first_touch_at": _to_ms(lead.get("first_touch_at")),
        "stl_rep": lead.get("owner", ""),
        "stl_source": lead.get("source", ""),
        "stl_segment": lead.get("segment", ""),
    }


def from_hubspot(p: dict) -> dict | None:
    if not p.get("stl_lead_id"):
        return None
    return {
        "lead_id": p["stl_lead_id"],
        "created_at": _from_value(p.get("stl_created_at")),
        "routed_at": _from_value(p.get("stl_routed_at")),
        "first_touch_at": _from_value(p.get("stl_first_touch_at")),
        "owner": p.get("stl_rep") or "",
        "source": p.get("stl_source") or "",
        "segment": p.get("stl_segment") or "",
    }
