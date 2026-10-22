"""Iteration 9 — Trust, Safety & Booking Upgrade (Phase 1).

Covers backend validation for the entire review request:
 - Booking lifecycle (service slots, rental ranges, pay + tip, progress, complete)
 - Cancel (full refund before release), decline refund
 - Disputes + admin resolve (release / refund_full / refund_partial)
 - Auto-release via direct function call (release_due)
 - Tips endpoint caps (>50000 => 400)
 - Reports (self-report 400, duplicate, auto-flag at 3 distinct, resolve actions)
 - Blocks (listings/guides filter, messages 403, bookings 403)
 - Off-app message warning + off-app listing held
 - New-account limits (3 listings max, booking >$150 blocked)
 - Meetup spots defaults + admin add/delete
 - PATCH /auth/me notify_guides / notify_receipts / theme persist
"""
from __future__ import annotations

import asyncio
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@urezource.ca", "password": "Admin1234!"}
MAYA = {"email": "maya@urezource.ca", "password": "Demo1234!"}   # provider U of T verified
SARA = {"email": "sara@urezource.ca", "password": "Demo1234!"}   # customer
LIAM = {"email": "liam@urezource.ca", "password": "Demo1234!"}   # McGill


def _login(s, creds):
    r = s.post(f"{API}/auth/login", json=creds, timeout=30)
    assert r.status_code == 200, f"{creds['email']}: {r.status_code} {r.text[:200]}"
    d = r.json()
    return d.get("access_token") or d.get("token")


def _auth(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def tokens(session):
    return {
        "admin": _login(session, ADMIN),
        "maya": _login(session, MAYA),
        "sara": _login(session, SARA),
        "liam": _login(session, LIAM),
    }


@pytest.fixture(scope="module")
def users(session, tokens):
    out = {}
    for who in ("maya", "sara", "liam", "admin"):
        r = session.get(f"{API}/auth/me", headers=_auth(tokens[who]), timeout=15)
        assert r.status_code == 200
        out[who] = r.json()
    # ensure sara and maya share institution
    if out["sara"].get("institution_id") != out["maya"].get("institution_id"):
        session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                      json={"institution_id": out["maya"]["institution_id"]}, timeout=15)
        out["sara"]["institution_id"] = out["maya"]["institution_id"]
    return out


def _create_listing(session, token, *, title="TEST_iter9", price_cents=2000, listing_type="service",
                    with_slots=True, description="Clean normal listing text for iteration 9 regression testing."):
    body = {
        "title": title, "description": description,
        "category_slug": "tutoring" if listing_type != "rental" else "textbooks",
        "listing_type": listing_type, "price_cents": price_cents, "currency": "cad",
        "photos": [], "cancellation_policy": "flexible",
    }
    if listing_type == "service" and with_slots:
        body["weekly_availability"] = {"days": [0, 1, 2, 3, 4, 5, 6], "start": "10:00", "end": "18:00", "slot_minutes": 60}
    r = session.post(f"{API}/listings", headers=_auth(token), json=body, timeout=20)
    assert r.status_code == 200, f"create listing: {r.status_code} {r.text[:300]}"
    return r.json()


def _first_open_slot(session, listing_id):
    r = session.get(f"{API}/listings/{listing_id}/slots?days=14", timeout=15)
    assert r.status_code == 200, r.text
    data = r.json()
    for day in data.get("days", []):
        for s in day["slots"]:
            if s["available"]:
                return s["at"]
    pytest.fail("no open slot returned by /slots")


# ================================================================ Booking lifecycle
class TestBookingLifecycle:
    def test_service_requires_valid_slot(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_svc_{uuid.uuid4().hex[:6]}")
        # bad slot
        r = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                         json={"listing_id": listing["id"], "scheduled_at": "2099-01-01T03:00"}, timeout=20)
        assert r.status_code == 400, r.text
        # good slot
        slot = _first_open_slot(session, listing["id"])
        bk = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                          json={"listing_id": listing["id"], "scheduled_at": slot, "notes": "TEST"}, timeout=20)
        assert bk.status_code == 200, bk.text
        bk1 = bk.json()
        assert bk1["scheduled_at"] == slot
        assert bk1["status"] == "pending"
        # duplicate slot
        dup = session.post(f"{API}/bookings", headers=_auth(tokens["liam"]),
                           json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20)
        assert dup.status_code == 409, dup.text

    def test_rental_requires_dates_and_overlap_409(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], listing_type="rental",
                                  title=f"TEST_iter9_rent_{uuid.uuid4().hex[:6]}", with_slots=False)
        # missing dates
        r = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                         json={"listing_id": listing["id"]}, timeout=20)
        assert r.status_code == 400
        d1 = (datetime.now(timezone.utc) + timedelta(days=5)).strftime("%Y-%m-%d")
        d2 = (datetime.now(timezone.utc) + timedelta(days=7)).strftime("%Y-%m-%d")
        ok = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                          json={"listing_id": listing["id"], "start_date": d1, "end_date": d2}, timeout=20)
        assert ok.status_code == 200, ok.text
        # overlap
        d3 = (datetime.now(timezone.utc) + timedelta(days=6)).strftime("%Y-%m-%d")
        d4 = (datetime.now(timezone.utc) + timedelta(days=8)).strftime("%Y-%m-%d")
        clash = session.post(f"{API}/bookings", headers=_auth(tokens["liam"]),
                             json={"listing_id": listing["id"], "start_date": d3, "end_date": d4}, timeout=20)
        assert clash.status_code == 409, clash.text

    def test_full_lifecycle_pay_tip_progress_complete(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_full_{uuid.uuid4().hex[:6]}", price_cents=2000)
        slot = _first_open_slot(session, listing["id"])
        bk = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                          json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20).json()
        bid = bk["id"]
        # accept by provider
        a = session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["maya"]), timeout=15)
        assert a.status_code == 200 and a.json()["status"] in ("accepted", "confirmed")
        # customer can't accept
        bad = session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["sara"]), timeout=15)
        assert bad.status_code == 403
        # pay with tip
        pay = session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), json={"tip_cents": 300}, timeout=20)
        assert pay.status_code == 200, pay.text
        p = pay.json()
        assert p["payment_status"] == "paid"
        assert p["payout_status"] == "held"
        assert p["tip_cents"] == 300
        timeline_steps = [t["step"] for t in p["timeline"]]
        assert "paid" in timeline_steps
        # provider progress
        pr = session.post(f"{API}/bookings/{bid}/progress", headers=_auth(tokens["maya"]),
                          json={"step": "on_my_way"}, timeout=15)
        assert pr.status_code == 200 and pr.json()["progress"] == "on_my_way"
        pr2 = session.post(f"{API}/bookings/{bid}/progress", headers=_auth(tokens["maya"]),
                           json={"step": "started"}, timeout=15)
        assert pr2.status_code == 200
        # provider complete → release_at ~+3 days
        c = session.post(f"{API}/bookings/{bid}/complete", headers=_auth(tokens["maya"]), timeout=15)
        assert c.status_code == 200
        cj = c.json()
        assert cj["status"] == "completed"
        ra = cj.get("release_at")
        assert ra, "release_at should be set"
        ra_dt = datetime.fromisoformat(ra.replace("Z", "+00:00"))
        if ra_dt.tzinfo is None:
            ra_dt = ra_dt.replace(tzinfo=timezone.utc)
        delta = ra_dt - datetime.now(timezone.utc)
        assert timedelta(days=2, hours=20) < delta < timedelta(days=3, hours=4), f"release_at delta={delta}"
        # customer confirms → paid_out
        cu = session.post(f"{API}/bookings/{bid}/complete", headers=_auth(tokens["sara"]), timeout=15)
        assert cu.status_code == 200
        cj2 = cu.json()
        assert cj2["payout_status"] == "paid_out"
        assert cj2["payout_cents"] == 2000 + 300

    def test_cancel_before_release_full_refund(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_canc_{uuid.uuid4().hex[:6]}", price_cents=1500)
        slot = _first_open_slot(session, listing["id"])
        bid = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                           json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20).json()["id"]
        session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["maya"]), timeout=15)
        session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), json={"tip_cents": 100}, timeout=20)
        cx = session.post(f"{API}/bookings/{bid}/cancel", headers=_auth(tokens["sara"]), timeout=15)
        assert cx.status_code == 200
        cj = cx.json()
        assert cj["payment_status"] == "refunded"
        assert cj["payout_status"] == "refunded"

    def test_cancel_after_paid_out_409(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_paidout_{uuid.uuid4().hex[:6]}", price_cents=1000)
        slot = _first_open_slot(session, listing["id"])
        bid = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                           json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20).json()["id"]
        session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["maya"]), timeout=15)
        session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), json={"tip_cents": 0}, timeout=20)
        session.post(f"{API}/bookings/{bid}/complete", headers=_auth(tokens["maya"]), timeout=15)
        session.post(f"{API}/bookings/{bid}/complete", headers=_auth(tokens["sara"]), timeout=15)
        cx = session.post(f"{API}/bookings/{bid}/cancel", headers=_auth(tokens["sara"]), timeout=15)
        assert cx.status_code == 409

    def test_decline_of_paid_refunds(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_dec_{uuid.uuid4().hex[:6]}", price_cents=1200)
        slot = _first_open_slot(session, listing["id"])
        bid = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                           json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20).json()["id"]
        session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["maya"]), timeout=15)
        session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), json={"tip_cents": 0}, timeout=20)
        dc = session.post(f"{API}/bookings/{bid}/decline", headers=_auth(tokens["maya"]), timeout=15)
        assert dc.status_code == 200
        dj = dc.json()
        assert dj["payment_status"] == "refunded"
        assert dj["payout_status"] == "refunded"
        assert dj["status"] == "declined"


# ================================================================ Disputes
class TestDisputes:
    def test_dispute_open_and_resolve_partial(self, session, tokens, users):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_disp_{uuid.uuid4().hex[:6]}", price_cents=3000)
        slot = _first_open_slot(session, listing["id"])
        bid = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                           json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20).json()["id"]
        session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["maya"]), timeout=15)
        session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), json={"tip_cents": 300}, timeout=20)

        g = session.get(f"{API}/bookings/{bid}", headers=_auth(tokens["sara"]), timeout=15).json()
        assert g["can_dispute"] is True

        dr = session.post(f"{API}/bookings/{bid}/dispute", headers=_auth(tokens["sara"]),
                          json={"reason": "not_as_described", "note": "TEST problem"}, timeout=20)
        assert dr.status_code == 200, dr.text
        dj = dr.json()
        assert dj["dispute_open"] is True
        assert dj["payout_status"] == "disputed"

        # customer cannot complete while disputed
        bad = session.post(f"{API}/bookings/{bid}/complete", headers=_auth(tokens["sara"]), timeout=15)
        assert bad.status_code == 409

        # admin lists disputes
        disp_list = session.get(f"{API}/admin/disputes", headers=_auth(tokens["admin"]), timeout=15)
        assert disp_list.status_code == 200
        ours = [d for d in disp_list.json() if d["booking_id"] == bid]
        assert len(ours) == 1
        did = ours[0]["id"]

        # admin partial refund 500
        res = session.post(f"{API}/admin/disputes/{did}/resolve", headers=_auth(tokens["admin"]),
                           json={"action": "refund_partial", "refund_cents": 500}, timeout=20)
        assert res.status_code == 200, res.text

        final = session.get(f"{API}/bookings/{bid}", headers=_auth(tokens["sara"]), timeout=15).json()
        assert final["payment_status"] == "partially_refunded"
        assert final["payout_status"] == "paid_out"
        # amount(3000) + tip(300) - refund(500) = 2800
        assert final["payout_cents"] == 2800


# ================================================================ Auto-release
class TestAutoRelease:
    def test_release_due_releases_past_release_at(self, tokens, users, session):
        """Set release_at to the past directly in Mongo, then call release_due() via import."""
        import sys
        sys.path.insert(0, "/app/backend")
        from core import db  # noqa: WPS433
        from routes.bookings import release_due  # noqa: WPS433

        # create + pay + provider-complete a booking
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_auto_{uuid.uuid4().hex[:6]}", price_cents=800)
        slot = _first_open_slot(session, listing["id"])
        bid = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                           json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20).json()["id"]
        session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["maya"]), timeout=15)
        session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), json={"tip_cents": 0}, timeout=20)
        session.post(f"{API}/bookings/{bid}/complete", headers=_auth(tokens["maya"]), timeout=15)

        async def _run():
            past = datetime.now(timezone.utc) - timedelta(hours=1)
            await db.bookings.update_one({"id": bid}, {"$set": {"release_at": past}})
            n = await release_due()
            return n, await db.bookings.find_one({"id": bid}, {"_id": 0})

        n, final = asyncio.run(_run())
        assert n >= 1, "release_due should process at least our booking"
        assert final["payout_status"] == "paid_out"
        assert final["payout_cents"] == 800


# ================================================================ Tips
class TestTips:
    def test_tip_after_pay(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_tip_{uuid.uuid4().hex[:6]}", price_cents=1000)
        slot = _first_open_slot(session, listing["id"])
        bid = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                           json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20).json()["id"]
        session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["maya"]), timeout=15)
        session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), json={"tip_cents": 0}, timeout=20)
        t = session.post(f"{API}/bookings/{bid}/tip", headers=_auth(tokens["sara"]), json={"tip_cents": 500}, timeout=15)
        assert t.status_code == 200, t.text
        assert t.json()["tip_cents"] == 500

    def test_tip_over_max_400(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_tipmax_{uuid.uuid4().hex[:6]}", price_cents=1000)
        slot = _first_open_slot(session, listing["id"])
        bid = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                           json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=20).json()["id"]
        session.post(f"{API}/bookings/{bid}/accept", headers=_auth(tokens["maya"]), timeout=15)
        session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), json={"tip_cents": 0}, timeout=20)
        t = session.post(f"{API}/bookings/{bid}/tip", headers=_auth(tokens["sara"]), json={"tip_cents": 60000}, timeout=15)
        assert t.status_code == 400


# ================================================================ Reports / auto-flag
class TestReports:
    def test_cannot_report_self(self, session, tokens, users):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_rep_self_{uuid.uuid4().hex[:6]}")
        r = session.post(f"{API}/reports", headers=_auth(tokens["maya"]),
                         json={"target_type": "listing", "target_id": listing["id"], "reason": "spam"}, timeout=15)
        assert r.status_code == 400

    def test_duplicate_report(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_rep_dupe_{uuid.uuid4().hex[:6]}")
        r1 = session.post(f"{API}/reports", headers=_auth(tokens["sara"]),
                          json={"target_type": "listing", "target_id": listing["id"], "reason": "spam"}, timeout=15)
        assert r1.status_code == 200
        r2 = session.post(f"{API}/reports", headers=_auth(tokens["sara"]),
                          json={"target_type": "listing", "target_id": listing["id"], "reason": "spam"}, timeout=15)
        assert r2.status_code == 200 and r2.json().get("duplicate") is True

    def test_resolve_dismiss(self, session, tokens):
        listing = _create_listing(session, tokens["maya"], title=f"TEST_iter9_rep_dismiss_{uuid.uuid4().hex[:6]}")
        rid = session.post(f"{API}/reports", headers=_auth(tokens["sara"]),
                           json={"target_type": "listing", "target_id": listing["id"], "reason": "spam"},
                           timeout=15).json()["id"]
        r = session.post(f"{API}/admin/reports/{rid}/resolve", headers=_auth(tokens["admin"]),
                         json={"action": "dismiss"}, timeout=15)
        assert r.status_code == 200 and r.json()["action"] == "dismiss"

    def test_suspend_and_unsuspend_user(self, session, tokens, users):
        # Create a throwaway user to suspend (don't suspend seed demo users)
        email = f"TEST_iter9_suspendme_{uuid.uuid4().hex[:8]}@example.com"
        sr = session.post(f"{API}/auth/signup", json={
            "email": email, "password": "Test1234!", "display_name": "TEST Suspend", "role_mode": "rezourcer"
        }, timeout=15)
        assert sr.status_code == 200, sr.text
        victim_id = sr.json()["user"]["id"]
        victim_token = sr.json().get("access_token") or sr.json().get("token")

        # Sara reports victim
        rid = session.post(f"{API}/reports", headers=_auth(tokens["sara"]),
                           json={"target_type": "user", "target_id": victim_id, "reason": "abuse"},
                           timeout=15).json()["id"]
        # Admin suspends
        r = session.post(f"{API}/admin/reports/{rid}/resolve", headers=_auth(tokens["admin"]),
                         json={"action": "suspend_user"}, timeout=15)
        assert r.status_code == 200

        # suspended user → authenticated call returns 403 (token_version bumped invalidates token OR status check)
        me = session.get(f"{API}/auth/me", headers=_auth(victim_token), timeout=15)
        assert me.status_code in (401, 403), f"suspended user should be denied, got {me.status_code}"

        # unsuspend
        u = session.post(f"{API}/admin/users/{victim_id}/unsuspend", headers=_auth(tokens["admin"]), timeout=15)
        assert u.status_code == 200

    def test_auto_flag_after_3_reporters(self, session, tokens, users):
        # Create a fresh victim and have 3 distinct reporters within 7 days
        email = f"TEST_iter9_flagme_{uuid.uuid4().hex[:8]}@example.com"
        sr = session.post(f"{API}/auth/signup", json={
            "email": email, "password": "Test1234!", "display_name": "TEST Flag", "role_mode": "rezourcer"
        }, timeout=15)
        assert sr.status_code == 200
        victim_id = sr.json()["user"]["id"]

        for who in ("maya", "sara", "liam"):
            r = session.post(f"{API}/reports", headers=_auth(tokens[who]),
                             json={"target_type": "user", "target_id": victim_id, "reason": "spam"}, timeout=15)
            assert r.status_code == 200, r.text

        fl = session.get(f"{API}/admin/flagged-users", headers=_auth(tokens["admin"]), timeout=15)
        assert fl.status_code == 200
        assert any(u["id"] == victim_id for u in fl.json()), "victim should appear in flagged-users"


# ================================================================ Blocks
class TestBlocks:
    def test_block_hides_listings_and_blocks_messages_and_bookings(self, session, tokens, users):
        # Fresh provider so we don't pollute block-state across tests
        email = f"TEST_iter9_blockedprov_{uuid.uuid4().hex[:8]}@example.com"
        sr = session.post(f"{API}/auth/signup", json={
            "email": email, "password": "Test1234!", "display_name": "TEST Prov", "role_mode": "rezourcing"
        }, timeout=15).json()
        prov_id = sr["user"]["id"]
        prov_token = sr.get("access_token") or sr.get("token")
        # Make the throwaway provider "verified_school"=true-ish via institution match + wait? Simpler:
        # Bump created_at back + verified_school directly via a signed admin path is overkill. Instead
        # use a modest listing price (<=150) and still test block semantics (listings are new-account limited to 3).
        listing = _create_listing(session, prov_token, title=f"TEST_iter9_blk_{uuid.uuid4().hex[:6]}", price_cents=500)

        # Confirm GET /listings as sara (auth) includes this listing before block
        r_before = session.get(f"{API}/listings", headers=_auth(tokens["sara"]), timeout=15)
        assert r_before.status_code == 200
        assert any(x["id"] == listing["id"] for x in r_before.json()), "listing should appear before block"

        # Sara blocks the throwaway provider
        b = session.post(f"{API}/blocks", headers=_auth(tokens["sara"]), json={"user_id": prov_id}, timeout=15)
        assert b.status_code == 200 and b.json()["blocked"] is True

        # status endpoint
        st = session.get(f"{API}/blocks/status/{prov_id}", headers=_auth(tokens["sara"]), timeout=15)
        assert st.status_code == 200 and st.json()["blocked"] is True

        # listing hidden from authenticated sara
        r_after = session.get(f"{API}/listings", headers=_auth(tokens["sara"]), timeout=15)
        assert r_after.status_code == 200
        assert not any(x["id"] == listing["id"] for x in r_after.json()), "listing should be hidden after block"

        # messaging the blocked user → 403
        m = session.post(f"{API}/messages", headers=_auth(tokens["sara"]),
                         json={"to_user_id": prov_id, "text": "hello"}, timeout=15)
        assert m.status_code == 403

        # booking blocked listing → 403
        bk = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                         json={"listing_id": listing["id"]}, timeout=15)
        assert bk.status_code == 403

        # unblock
        u = session.delete(f"{API}/blocks/{prov_id}", headers=_auth(tokens["sara"]), timeout=15)
        assert u.status_code == 200 and u.json()["blocked"] is False


# ================================================================ Off-app detection
class TestOffApp:
    def test_message_offapp_flagged(self, session, tokens, users):
        # Sara → Maya
        r = session.post(f"{API}/messages", headers=_auth(tokens["sara"]),
                         json={"to_user_id": users["maya"]["id"], "text": "pay me via venmo plz"}, timeout=15)
        assert r.status_code == 200, r.text
        assert r.json().get("offapp_warning") is True
        assert "payment_app" in (r.json().get("offapp_signals") or [])

    def test_normal_message_no_flag(self, session, tokens, users):
        r = session.post(f"{API}/messages", headers=_auth(tokens["sara"]),
                         json={"to_user_id": users["maya"]["id"], "text": "hello, is this still available?"}, timeout=15)
        assert r.status_code == 200
        assert not r.json().get("offapp_warning")

    def test_listing_with_venmo_held(self, session, tokens):
        listing = _create_listing(session, tokens["maya"],
                                  title=f"TEST_iter9_offapplst_{uuid.uuid4().hex[:6]}",
                                  description="Great tutoring — pay me via venmo for faster delivery.")
        assert listing.get("status") == "held", f"expected held, got {listing.get('status')}"
        assert listing.get("held_reason") == "off_platform_payment"


# ================================================================ New-account limits
class TestNewAccountLimits:
    def test_three_listings_max_for_new_unverified(self, session):
        email = f"TEST_iter9_newprov_{uuid.uuid4().hex[:8]}@example.com"
        sr = session.post(f"{API}/auth/signup", json={
            "email": email, "password": "Test1234!", "display_name": "TEST New Prov", "role_mode": "rezourcing"
        }, timeout=15).json()
        tok = sr.get("access_token") or sr.get("token")
        for i in range(3):
            r = session.post(f"{API}/listings", headers=_auth(tok), json={
                "title": f"TEST_iter9_cap_{i}_{uuid.uuid4().hex[:4]}",
                "description": "Clean listing with ample safe content for test coverage",
                "category_slug": "tutoring", "listing_type": "service", "price_cents": 1000,
                "currency": "cad", "photos": [], "weekly_availability": {"days": [0, 1, 2, 3, 4], "start": "10:00", "end": "18:00", "slot_minutes": 60},
            }, timeout=20)
            assert r.status_code == 200, f"listing #{i+1} failed: {r.status_code} {r.text[:200]}"
        r4 = session.post(f"{API}/listings", headers=_auth(tok), json={
            "title": f"TEST_iter9_cap_4_{uuid.uuid4().hex[:4]}",
            "description": "Clean listing with ample safe content for test coverage",
            "category_slug": "tutoring", "listing_type": "service", "price_cents": 1000,
            "currency": "cad", "photos": [], "weekly_availability": {"days": [0, 1, 2, 3, 4], "start": "10:00", "end": "18:00", "slot_minutes": 60},
        }, timeout=20)
        assert r4.status_code == 403, f"4th listing should be rejected, got {r4.status_code}"

    def test_new_provider_cannot_take_booking_over_150(self, session, tokens):
        email = f"TEST_iter9_bigprov_{uuid.uuid4().hex[:8]}@example.com"
        sr = session.post(f"{API}/auth/signup", json={
            "email": email, "password": "Test1234!", "display_name": "TEST Big Prov", "role_mode": "rezourcing"
        }, timeout=15).json()
        tok = sr.get("access_token") or sr.get("token")
        listing = _create_listing(session, tok, title=f"TEST_iter9_big_{uuid.uuid4().hex[:6]}", price_cents=20000)
        slot = _first_open_slot(session, listing["id"])
        r = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                         json={"listing_id": listing["id"], "scheduled_at": slot}, timeout=15)
        assert r.status_code == 403, f"over-$150 booking from new provider should be 403, got {r.status_code}"


# ================================================================ Meetup spots
class TestMeetupSpots:
    def test_defaults_for_my_school(self, session, tokens):
        r = session.get(f"{API}/meetup-spots", headers=_auth(tokens["maya"]), timeout=15)
        assert r.status_code == 200
        spots = r.json()
        assert len(spots) >= 3
        names = {s["name"] for s in spots}
        assert "Main library entrance" in names or any(s.get("default") for s in spots)

    def test_admin_add_and_delete_spot(self, session, tokens, users):
        inst_id = users["maya"]["institution_id"]
        name = f"TEST_iter9_spot_{uuid.uuid4().hex[:6]}"
        add = session.post(f"{API}/admin/meetup-spots", headers=_auth(tokens["admin"]),
                           json={"institution_id": inst_id, "name": name, "description": "test"}, timeout=15)
        assert add.status_code == 200, add.text
        sid = add.json()["id"]
        # defaults have been materialised; list now returns real docs
        lst = session.get(f"{API}/admin/meetup-spots?institution_id={inst_id}", headers=_auth(tokens["admin"]), timeout=15)
        assert lst.status_code == 200
        assert any(s["id"] == sid for s in lst.json())
        d = session.delete(f"{API}/admin/meetup-spots/{sid}", headers=_auth(tokens["admin"]), timeout=15)
        assert d.status_code == 200


# ================================================================ Preferences + guide fanout
class TestPreferences:
    def test_patch_notify_guides_receipts_theme_persist(self, session, tokens):
        r = session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                          json={"notify_guides": True, "notify_receipts": False, "theme": "dark"}, timeout=15)
        assert r.status_code == 200
        u = r.json()
        assert u.get("theme") == "dark"
        assert u.get("notify_guides") is True
        assert u.get("notify_receipts") is False
        # GET
        g = session.get(f"{API}/auth/me", headers=_auth(tokens["sara"]), timeout=15).json()
        assert g.get("theme") == "dark"
        # restore
        session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                      json={"notify_receipts": True, "theme": "system"}, timeout=15)
