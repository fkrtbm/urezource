"""Iteration 12 — Marketplace Revenue & Provider Profiles Phase 1.
Fees tiers/preview, profile fields (bio/offer/skills/website), favourite providers, earnings,
instant payout guard, admin revenue (+csv), booking platform_fee_cents per tier (with slots)."""
from __future__ import annotations

import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@urezource.ca", "password": "Admin1234!"}
MAYA = {"email": "maya@urezource.ca", "password": "Demo1234!"}
SARA = {"email": "sara@urezource.ca", "password": "Demo1234!"}
LIAM = {"email": "liam@urezource.ca", "password": "Demo1234!"}


def _auth(t):
    return {"Authorization": f"Bearer {t}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def s():
    x = requests.Session()
    x.headers.update({"Content-Type": "application/json"})
    return x


@pytest.fixture(scope="module")
def tok(s):
    out = {}
    for k, c in (("admin", ADMIN), ("maya", MAYA), ("sara", SARA), ("liam", LIAM)):
        r = s.post(f"{API}/auth/login", json=c, timeout=30)
        if r.status_code != 200:
            pytest.skip(f"login failed {c['email']} {r.status_code}")
        out[k] = r.json()["access_token"]
    return out


@pytest.fixture(scope="module")
def me(s, tok):
    return {k: s.get(f"{API}/auth/me", headers=_auth(v), timeout=15).json() for k, v in tok.items()}


# ---------------------------------------------------------------- fees
class TestFees:
    def test_fee_table(self, s):
        r = s.get(f"{API}/fees", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert [t["percent"] for t in d["tiers"]] == [20, 17.5, 15]  # v3 tiers (iteration 16)
        assert [t["up_to_cents"] for t in d["tiers"]] == [5000, 20000, None]
        assert d["processing"] == {"percent": 2.9, "fixed_cents": 30, "split": "50/50"}
        assert d["instant_payout"] == {"percent": 1.5, "min_cents": 60}

    @pytest.mark.parametrize("price,bps,cut,proc", [
        (4000, 2000, 800, 146),    # 4000*2.9%=116+30 (v3: 20%)
        (5000, 2000, 1000, 175),   # boundary inclusive -> 20%
        (6000, 1750, 1050, 204),   # 174+30 (17.5%)
        (20000, 1750, 3500, 610),  # boundary inclusive -> 17.5%
        (25000, 1500, 3750, 755),  # 725+30 (15%)
    ])
    def test_preview_math(self, s, price, bps, cut, proc):
        d = s.get(f"{API}/fees/preview", params={"price_cents": price}, timeout=15).json()
        assert d["cut_bps"] == bps and d["platform_cut_cents"] == cut and d["processing_cents"] == proc
        assert d["provider_processing_cents"] == proc // 2
        assert d["platform_processing_cents"] == proc - proc // 2
        assert d["net_cents"] == price - cut - proc // 2
        assert d["platform_net_cents"] == cut - (proc - proc // 2)

    def test_preview_edge(self, s):
        assert s.get(f"{API}/fees/preview", params={"price_cents": 0}, timeout=15).json()["net_cents"] == 0
        assert s.get(f"{API}/fees/preview", params={"price_cents": -50}, timeout=15).json()["price_cents"] == 0

    def test_breakdown_with_tip_unit(self):
        import sys
        sys.path.insert(0, "/app/backend")
        import fees
        b = fees.breakdown(4000, 500)
        # processing on price+tip: 4500*2.9%=130.5->131 (+30)=161 ; provider share 80
        assert b["processing_cents"] == 161 and b["provider_processing_cents"] == 80
        assert b["net_cents"] == 4000 - 800 - 80 + 500
        assert b["platform_cut_cents"] == 800  # tip not cut (v3 20%)


# ---------------------------------------------------------------- profile
class TestProfile:
    def test_patch_profile_fields_and_public(self, s, tok, me):
        body = {"bio": "TEST bio " + uuid.uuid4().hex[:6], "offer": "Calculus tutoring for first years",
                "skills": ["Calculus", " Physics ", "", "Chem", "Bio", "Stats"], "website": "https://example.com/sara"}
        r = s.patch(f"{API}/auth/me", headers=_auth(tok["sara"]), json=body, timeout=15)
        # 6 entries > max_length=5 -> pydantic 422
        assert r.status_code == 422
        body["skills"] = ["Calculus", " Physics ", "", "Chem", "Bio"]
        r = s.patch(f"{API}/auth/me", headers=_auth(tok["sara"]), json=body, timeout=15)
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["skills"] == ["Calculus", "Physics", "Chem", "Bio"]
        pub = s.get(f"{API}/users/{me['sara']['id']}", timeout=15).json()
        assert pub["bio"] == body["bio"] and pub["offer"] == body["offer"]
        assert pub["skills"] == ["Calculus", "Physics", "Chem", "Bio"] and pub["website"] == "https://example.com/sara"
        assert "email" not in pub and "hashed_password" not in pub

    def test_lengths_rejected(self, s, tok):
        assert s.patch(f"{API}/auth/me", headers=_auth(tok["sara"]), json={"bio": "x" * 301}, timeout=15).status_code == 422
        assert s.patch(f"{API}/auth/me", headers=_auth(tok["sara"]), json={"offer": "x" * 601}, timeout=15).status_code == 422

    @pytest.mark.parametrize("url", ["http://example.com", "notaurl", "javascript:alert(1)", "https://bad url.com"])
    def test_invalid_website(self, s, tok, url):
        r = s.patch(f"{API}/auth/me", headers=_auth(tok["sara"]), json={"website": url}, timeout=15)
        assert r.status_code == 400, f"{url}: {r.status_code}"

    def test_clear_website_and_same_name_ok(self, s, tok, me):
        r = s.patch(f"{API}/auth/me", headers=_auth(tok["sara"]),
                    json={"website": "", "display_name": me["sara"]["display_name"]}, timeout=15)
        assert r.status_code == 200 and r.json()["website"] == ""


# ---------------------------------------------------------------- favourites
class TestFavoriteProviders:
    def test_toggle_status_list(self, s, tok, me):
        h, pid = _auth(tok["liam"]), me["maya"]["id"]
        cur = s.get(f"{API}/favorites/providers/{pid}", headers=h, timeout=15).json()["favorite"]
        if cur:
            s.post(f"{API}/favorites/providers/{pid}", headers=h, timeout=15)
        before = s.get(f"{API}/users/{pid}", timeout=15).json()["favorites_count"]
        r = s.post(f"{API}/favorites/providers/{pid}", headers=h, timeout=15)
        assert r.status_code == 200 and r.json() == {"favorite": True}
        assert s.get(f"{API}/favorites/providers/{pid}", headers=h, timeout=15).json()["favorite"] is True
        assert s.get(f"{API}/users/{pid}", timeout=15).json()["favorites_count"] == before + 1
        lst = s.get(f"{API}/favorites/providers", headers=h, timeout=15).json()
        row = next((x for x in lst if x["provider"]["id"] == pid), None)
        assert row and isinstance(row["latest"], list) and len(row["latest"]) <= 3
        assert all(l["provider_id"] == pid and l["status"] == "active" for l in row["latest"])
        assert all("_id" not in l for x in lst for l in x["latest"])
        # toggle off
        assert s.post(f"{API}/favorites/providers/{pid}", headers=h, timeout=15).json() == {"favorite": False}
        assert s.get(f"{API}/users/{pid}", timeout=15).json()["favorites_count"] == before
        # leave Liam favouriting Maya for UI testing
        s.post(f"{API}/favorites/providers/{pid}", headers=h, timeout=15)

    def test_self_and_unknown(self, s, tok, me):
        h = _auth(tok["liam"])
        assert s.post(f"{API}/favorites/providers/{me['liam']['id']}", headers=h, timeout=15).status_code == 400
        assert s.post(f"{API}/favorites/providers/nope-{uuid.uuid4().hex}", headers=h, timeout=15).status_code == 404
        assert s.get(f"{API}/favorites/providers", timeout=15).status_code in (401, 403)


# ---------------------------------------------------------------- earnings
class TestEarnings:
    def test_earnings_shape(self, s, tok):
        r = s.get(f"{API}/earnings", headers=_auth(tok["maya"]), timeout=20)
        assert r.status_code == 200
        d = r.json()
        for k in ("held_cents", "upcoming_cents", "paid_out_cents", "tips_cents", "lifetime_cents"):
            assert isinstance(d[k], int)
        assert d["lifetime_cents"] == d["held_cents"] + d["upcoming_cents"] + d["paid_out_cents"]
        assert isinstance(d["recent"], list) and isinstance(d["stripe_connected"], bool)

    def test_payouts_list(self, s, tok):
        r = s.get(f"{API}/earnings/payouts", headers=_auth(tok["maya"]), timeout=15)
        assert r.status_code == 200 and isinstance(r.json(), list)

    def test_instant_payout_without_stripe(self, s, tok, me):
        r = s.post(f"{API}/earnings/instant-payout", headers=_auth(tok["liam"]), timeout=30)
        if me["liam"].get("stripe_account_id"):
            assert r.status_code == 409  # connected but no balance
        else:
            assert r.status_code == 409 and "payout" in r.json()["detail"].lower()

    def test_unauth(self, s):
        assert s.get(f"{API}/earnings", timeout=15).status_code in (401, 403)


# ---------------------------------------------------------------- admin revenue
class TestAdminRevenue:
    def test_admin_revenue(self, s, tok):
        r = s.get(f"{API}/admin/revenue", headers=_auth(tok["admin"]), timeout=20)
        assert r.status_code == 200
        d = r.json()
        for k in ("today", "month", "all_time", "processing_cents", "net_cents", "held_for_providers_cents"):
            assert isinstance(d[k], int)
        assert d["today"] <= d["month"] <= d["all_time"]

    def test_admin_revenue_csv(self, s, tok):
        r = s.get(f"{API}/admin/revenue.csv", headers=_auth(tok["admin"]), timeout=20)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
        assert r.text.splitlines()[0].startswith("booking_id,paid_at,listing,price,tip,fee_pct")
        r2 = s.get(f"{API}/admin/revenue.csv", params={"month": "2001-01"}, headers=_auth(tok["admin"]), timeout=20)
        assert len(r2.text.strip().splitlines()) == 1

    def test_forbidden_for_normal(self, s, tok):
        assert s.get(f"{API}/admin/revenue", headers=_auth(tok["maya"]), timeout=15).status_code == 403
        assert s.get(f"{API}/admin/revenue.csv", headers=_auth(tok["maya"]), timeout=15).status_code == 403


# ---------------------------------------------------------------- bookings fee per tier
def _first_open_slot(s, lid):
    d = s.get(f"{API}/listings/{lid}/slots", params={"days": 14}, timeout=15).json()
    for day in d.get("days", []):
        for sl in day["slots"]:
            if sl["available"]:
                return sl["at"]
    pytest.fail("no open slot")


class TestBookingFee:
    @pytest.mark.parametrize("price,fee", [(4000, 800), (6000, 1050), (25000, 3750)])  # v3 tiers
    def test_platform_fee_per_tier(self, s, tok, me, price, fee):
        body = {"title": f"TEST_iter12_{price}_{uuid.uuid4().hex[:5]}", "description": "Clean listing for iteration 12 fee regression tests.",
                "category_slug": "tutoring", "listing_type": "service", "price_cents": price, "currency": "cad", "photos": [],
                "cancellation_policy": "flexible",
                "weekly_availability": {"days": [0, 1, 2, 3, 4, 5, 6], "start": "09:00", "end": "20:00", "slot_minutes": 60}}
        r = s.post(f"{API}/listings", headers=_auth(tok["maya"]), json=body, timeout=20)
        assert r.status_code == 200, r.text[:300]
        lid = r.json()["id"]
        try:
            # missing slot -> 400
            r = s.post(f"{API}/bookings", headers=_auth(tok["liam"]), json={"listing_id": lid}, timeout=20)
            assert r.status_code == 400
            slot = _first_open_slot(s, lid)
            r = s.post(f"{API}/bookings", headers=_auth(tok["liam"]), json={"listing_id": lid, "scheduled_at": slot}, timeout=20)
            if r.status_code == 403 and "new to uRezource" in r.text:
                pytest.skip("provider limited to $150")
            assert r.status_code == 200, r.text[:300]
            b = r.json()
            assert b["amount_cents"] == price and b["platform_fee_cents"] == fee and b["fee_model"] == "v2"
            g = s.get(f"{API}/bookings/{b['id']}", headers=_auth(tok["liam"]), timeout=15).json()
            assert g.get("platform_fee_cents", fee) == fee
            s.post(f"{API}/bookings/{b['id']}/cancel", headers=_auth(tok["liam"]), json={}, timeout=20)
        finally:
            s.delete(f"{API}/listings/{lid}", headers=_auth(tok["maya"]), timeout=15)
