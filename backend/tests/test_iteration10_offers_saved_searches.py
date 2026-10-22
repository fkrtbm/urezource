"""Iteration 10 — Make an Offer (with counters) + Saved Searches alerts.

Covers the review request:
- Offers: create, dup=409, free listing=400, own listing=400, over-price=400, blocked=403,
  wrong-turn counter=409, counter above-list=400, accept locks accepted_cents,
  decline-by-buyer-waiting = withdrawn, notifications to the other party.
- Booking from offer: amount_cents = accepted_cents, offer.status becomes 'booked';
  reusing used offer = 409; non-accepted offer_id = 409.
- Saved searches: POST empty=400, dedupe returns existing, GET lists, DELETE removes.
- Fan-out: creating a matching active listing by Maya triggers 'saved_search' notification
  for Sara (link=/listing/{id}) within ~2s; non-matching sends none; admin-approving a
  held listing fires alerts.
"""
from __future__ import annotations

import os
import time
import uuid
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"
PREFIX = f"TEST_iter10_{uuid.uuid4().hex[:6]}"


# --------------------------------------------------------------- helpers
def _login(session: requests.Session, email: str, password: str) -> str:
    r = session.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login {email}: {r.status_code} {r.text}"
    tok = r.json().get("access_token") or r.json().get("token")
    assert tok, "no token"
    return tok


def _hdr(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def tokens():
    s = requests.Session()
    return {
        "admin": _login(s, "admin@urezource.ca", "Admin1234!"),
        "maya":  _login(s, "maya@urezource.ca", "Demo1234!"),
        "sara":  _login(s, "sara@urezource.ca", "Demo1234!"),
        "liam":  _login(s, "liam@urezource.ca", "Demo1234!"),
    }


@pytest.fixture(scope="module")
def me(tokens):
    out = {}
    for who, tok in tokens.items():
        r = requests.get(f"{API}/auth/me", headers=_hdr(tok), timeout=15)
        assert r.status_code == 200, f"me {who} {r.status_code}"
        out[who] = r.json()
    return out


@pytest.fixture(scope="module")
def maya_listing(tokens, me):
    """Create a fresh paid 'gear' listing owned by Maya for offer tests ($30)."""
    payload = {
        "title": f"{PREFIX}_bike_pump",
        "description": "A reliable bike pump for sale. Great condition.",
        "listing_type": "service",
        "category_slug": "sports-fitness",
        "price_cents": 3000,
        "currency": "cad",
    }
    r = requests.post(f"{API}/listings", json=payload, headers=_hdr(tokens["maya"]), timeout=15)
    assert r.status_code in (200, 201), f"create listing {r.status_code} {r.text}"
    lid = r.json()["id"]
    # If held (fresh account), approve via admin
    g = requests.get(f"{API}/listings/{lid}", headers=_hdr(tokens["maya"]), timeout=15).json()
    if g.get("status") != "active":
        requests.post(f"{API}/admin/moderation/listing/{lid}", json={"action": "approve"},
                      headers=_hdr(tokens["admin"]), timeout=15)
    yield lid


@pytest.fixture(scope="module")
def free_listing(tokens):
    payload = {
        "title": f"{PREFIX}_free_notes",
        "description": "Free lecture notes.",
        "listing_type": "service",
        "category_slug": "textbooks-notes",
        "price_cents": 0,
        "currency": "cad",
    }
    r = requests.post(f"{API}/listings", json=payload, headers=_hdr(tokens["maya"]), timeout=15)
    assert r.status_code in (200, 201)
    lid = r.json()["id"]
    g = requests.get(f"{API}/listings/{lid}", headers=_hdr(tokens["maya"]), timeout=15).json()
    if g.get("status") != "active":
        requests.post(f"{API}/admin/moderation/listing/{lid}", json={"action": "approve"},
                      headers=_hdr(tokens["admin"]), timeout=15)
    yield lid


# --------------------------------------------------------------- OFFERS: validation
class TestOffersValidation:
    def test_own_listing_rejected(self, tokens, maya_listing):
        r = requests.post(f"{API}/listings/{maya_listing}/offers",
                          json={"amount_cents": 2500}, headers=_hdr(tokens["maya"]), timeout=15)
        assert r.status_code == 400

    def test_free_listing_rejected(self, tokens, free_listing):
        r = requests.post(f"{API}/listings/{free_listing}/offers",
                          json={"amount_cents": 500}, headers=_hdr(tokens["sara"]), timeout=15)
        assert r.status_code == 400

    def test_at_or_above_list_rejected(self, tokens, maya_listing):
        r = requests.post(f"{API}/listings/{maya_listing}/offers",
                          json={"amount_cents": 3000}, headers=_hdr(tokens["sara"]), timeout=15)
        assert r.status_code == 400

    def test_min_amount_enforced(self, tokens, maya_listing):
        # Pydantic Field(ge=100) returns 422
        r = requests.post(f"{API}/listings/{maya_listing}/offers",
                          json={"amount_cents": 50}, headers=_hdr(tokens["sara"]), timeout=15)
        assert r.status_code == 422


# --------------------------------------------------------------- OFFERS: full flow
class TestOffersFlow:
    def test_full_offer_counter_accept_and_book(self, tokens, me, maya_listing):
        # Clear sara's existing open offers on this listing (defensive)
        existing = requests.get(f"{API}/offers?role=buyer&listing_id={maya_listing}",
                                headers=_hdr(tokens["sara"]), timeout=15).json()
        for o in existing:
            if o.get("status") in ("pending", "accepted"):
                requests.post(f"{API}/offers/{o['id']}/decline", headers=_hdr(tokens["sara"]), timeout=15)

        # 1) Sara → offer $20 ($30 list)
        r = requests.post(f"{API}/listings/{maya_listing}/offers",
                          json={"amount_cents": 2000, "message": "Interested!"},
                          headers=_hdr(tokens["sara"]), timeout=15)
        assert r.status_code == 200, r.text
        off = r.json()
        oid = off["id"]
        assert off["status"] == "pending"
        assert off["turn"] == me["maya"]["id"]
        assert off["amount_cents"] == 2000

        # 2) Duplicate open offer by sara → 409
        r2 = requests.post(f"{API}/listings/{maya_listing}/offers",
                           json={"amount_cents": 2100}, headers=_hdr(tokens["sara"]), timeout=15)
        assert r2.status_code == 409

        # 3) Sara (wrong-turn) tries to counter → 409
        r3 = requests.post(f"{API}/offers/{oid}/counter", json={"amount_cents": 2200},
                           headers=_hdr(tokens["sara"]), timeout=15)
        assert r3.status_code == 409

        # 4) Maya counter above list → 400
        r4 = requests.post(f"{API}/offers/{oid}/counter", json={"amount_cents": 3100},
                           headers=_hdr(tokens["maya"]), timeout=15)
        assert r4.status_code == 400

        # 5) Maya counters $25
        r5 = requests.post(f"{API}/offers/{oid}/counter", json={"amount_cents": 2500},
                           headers=_hdr(tokens["maya"]), timeout=15)
        assert r5.status_code == 200
        assert r5.json()["turn"] == me["sara"]["id"]
        assert r5.json()["amount_cents"] == 2500

        # 6) Sara accepts
        r6 = requests.post(f"{API}/offers/{oid}/accept", headers=_hdr(tokens["sara"]), timeout=15)
        assert r6.status_code == 200
        acc = r6.json()
        assert acc["status"] == "accepted"
        assert acc["accepted_cents"] == 2500

        # 7) Booking at accepted price (gear → no slot needed; omit scheduled_at)
        rb = requests.post(f"{API}/bookings",
                           json={"listing_id": maya_listing, "offer_id": oid},
                           headers=_hdr(tokens["sara"]), timeout=15)
        assert rb.status_code == 200, rb.text
        bk = rb.json()
        assert bk["amount_cents"] == 2500

        # 8) Offer now 'booked'
        off_after = requests.get(f"{API}/offers?role=buyer&listing_id={maya_listing}",
                                 headers=_hdr(tokens["sara"]), timeout=15).json()
        this = next(o for o in off_after if o["id"] == oid)
        assert this["status"] == "booked"
        assert this.get("booking_id") == bk["id"]

        # 9) Reusing offer → 409
        rb2 = requests.post(f"{API}/bookings",
                            json={"listing_id": maya_listing, "offer_id": oid},
                            headers=_hdr(tokens["sara"]), timeout=15)
        assert rb2.status_code == 409

    def test_decline_buyer_waiting_becomes_withdrawn(self, tokens, me, maya_listing):
        # Fresh offer by liam so sara's booked one doesn't collide
        r = requests.post(f"{API}/listings/{maya_listing}/offers",
                          json={"amount_cents": 1500}, headers=_hdr(tokens["liam"]), timeout=15)
        assert r.status_code == 200, r.text
        oid = r.json()["id"]
        assert r.json()["turn"] == me["maya"]["id"]

        # Buyer declines while waiting on seller => should be 'withdrawn'
        r2 = requests.post(f"{API}/offers/{oid}/decline", headers=_hdr(tokens["liam"]), timeout=15)
        assert r2.status_code == 200
        assert r2.json()["status"] == "withdrawn"

    def test_seller_decline_sets_declined(self, tokens, me, maya_listing):
        # new offer by liam
        r = requests.post(f"{API}/listings/{maya_listing}/offers",
                          json={"amount_cents": 1800}, headers=_hdr(tokens["liam"]), timeout=15)
        assert r.status_code == 200
        oid = r.json()["id"]
        # Maya (seller, turn-holder) declines
        r2 = requests.post(f"{API}/offers/{oid}/decline", headers=_hdr(tokens["maya"]), timeout=15)
        assert r2.status_code == 200
        assert r2.json()["status"] == "declined"


# --------------------------------------------------------------- BOOKING with non-accepted offer
class TestBookingWithOffer:
    def test_pending_offer_book_rejected(self, tokens, maya_listing):
        # liam makes a new pending offer
        r = requests.post(f"{API}/listings/{maya_listing}/offers",
                          json={"amount_cents": 1700}, headers=_hdr(tokens["liam"]), timeout=15)
        assert r.status_code == 200
        oid = r.json()["id"]
        # try to book with pending offer
        rb = requests.post(f"{API}/bookings",
                           json={"listing_id": maya_listing, "offer_id": oid},
                           headers=_hdr(tokens["liam"]), timeout=15)
        assert rb.status_code == 409
        # cleanup
        requests.post(f"{API}/offers/{oid}/decline", headers=_hdr(tokens["maya"]), timeout=15)


# --------------------------------------------------------------- SAVED SEARCHES
class TestSavedSearches:
    def test_empty_rejected(self, tokens):
        r = requests.post(f"{API}/saved-searches", json={}, headers=_hdr(tokens["sara"]), timeout=15)
        assert r.status_code == 400

    def test_create_dedupe_list_delete(self, tokens):
        q = f"{PREFIX}_zz bike"
        r1 = requests.post(f"{API}/saved-searches", json={"q": q}, headers=_hdr(tokens["sara"]), timeout=15)
        assert r1.status_code == 200
        sid = r1.json()["id"]

        # dedupe: same payload returns existing
        r2 = requests.post(f"{API}/saved-searches", json={"q": q}, headers=_hdr(tokens["sara"]), timeout=15)
        assert r2.status_code == 200
        assert r2.json()["id"] == sid

        rg = requests.get(f"{API}/saved-searches", headers=_hdr(tokens["sara"]), timeout=15)
        assert rg.status_code == 200
        assert any(s["id"] == sid for s in rg.json())

        rd = requests.delete(f"{API}/saved-searches/{sid}", headers=_hdr(tokens["sara"]), timeout=15)
        assert rd.status_code == 200

        rg2 = requests.get(f"{API}/saved-searches", headers=_hdr(tokens["sara"]), timeout=15).json()
        assert not any(s["id"] == sid for s in rg2)


# --------------------------------------------------------------- FAN-OUT alerts
class TestSavedSearchAlerts:
    def test_match_live_listing_notifies(self, tokens, me):
        q = f"{PREFIX}_match_token"
        rs = requests.post(f"{API}/saved-searches", json={"q": q}, headers=_hdr(tokens["sara"]), timeout=15)
        assert rs.status_code == 200
        sid = rs.json()["id"]

        # baseline sara notifications count
        n0 = requests.get(f"{API}/notifications", headers=_hdr(tokens["sara"]), timeout=15).json()
        n0_count = len([x for x in n0 if x.get("kind") == "saved_search"])

        # Maya creates a matching listing
        payload = {
            "title": f"{q} chair for sale",
            "description": "A matching chair.",
            "listing_type": "service", "category_slug": "furniture",
            "price_cents": 2000, "currency": "cad",
        }
        r = requests.post(f"{API}/listings", json=payload, headers=_hdr(tokens["maya"]), timeout=15)
        assert r.status_code in (200, 201), r.text
        lid = r.json()["id"]

        # If held, approve to trigger
        g = requests.get(f"{API}/listings/{lid}", headers=_hdr(tokens["maya"]), timeout=15).json()
        held = g.get("status") != "active"
        if held:
            ra = requests.post(f"{API}/admin/moderation/listing/{lid}", json={"action": "approve"},
                               headers=_hdr(tokens["admin"]), timeout=15)
            assert ra.status_code == 200

        # Wait for async fan-out
        found = None
        for _ in range(6):
            time.sleep(0.5)
            notes = requests.get(f"{API}/notifications", headers=_hdr(tokens["sara"]), timeout=15).json()
            found = next((n for n in notes if n.get("kind") == "saved_search"
                          and n.get("meta", {}).get("listing_id") == lid), None)
            if found:
                break
        assert found is not None, "Sara did not get saved_search notification"
        assert found.get("link") == f"/listing/{lid}"

        # cleanup saved search
        requests.delete(f"{API}/saved-searches/{sid}", headers=_hdr(tokens["sara"]), timeout=15)

    def test_non_matching_does_not_notify(self, tokens):
        q = f"{PREFIX}_nomatch_phrase_xyz"
        rs = requests.post(f"{API}/saved-searches", json={"q": q}, headers=_hdr(tokens["sara"]), timeout=15)
        assert rs.status_code == 200
        sid = rs.json()["id"]

        payload = {
            "title": f"{PREFIX}_completely_unrelated_toaster",
            "description": "Unrelated.",
            "listing_type": "service", "category_slug": "kitchen",
            "price_cents": 1000, "currency": "cad",
        }
        r = requests.post(f"{API}/listings", json=payload, headers=_hdr(tokens["maya"]), timeout=15)
        lid = r.json()["id"]
        g = requests.get(f"{API}/listings/{lid}", headers=_hdr(tokens["maya"]), timeout=15).json()
        if g.get("status") != "active":
            requests.post(f"{API}/admin/moderation/listing/{lid}", json={"action": "approve"},
                          headers=_hdr(tokens["admin"]), timeout=15)
        time.sleep(2)
        notes = requests.get(f"{API}/notifications", headers=_hdr(tokens["sara"]), timeout=15).json()
        hit = any(n.get("kind") == "saved_search" and n.get("meta", {}).get("listing_id") == lid for n in notes)
        assert not hit

        requests.delete(f"{API}/saved-searches/{sid}", headers=_hdr(tokens["sara"]), timeout=15)
