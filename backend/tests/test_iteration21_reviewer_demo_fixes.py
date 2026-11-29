"""Iteration 21: App Store reviewer demo fixes — sample slots, demo paid booking side effects, legal date.
Run serially: pytest tests/test_iteration21_reviewer_demo_fixes.py -n 0
"""
import os
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

BASE = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/")
API = f"{BASE}/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
REVIEWER = ("reviewer@urezource.ca", os.environ["REVIEWER_PASSWORD"])
SELLER_EMAIL = "sample.seller@urezource.ca"
CREATED: list[str] = []


def login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed for {email}: {r.status_code} {r.text[:200]}")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def rev():
    return login(*REVIEWER)


@pytest.fixture(scope="module")
def samples():
    seller = DB.users.find_one({"email": SELLER_EMAIL})
    rows = {l["listing_type"]: l for l in DB.listings.find({"provider_id": seller["id"], "status": "reviewer_demo"}, {"_id": 0})}
    assert {"service", "rental", "guide"} <= set(rows), rows.keys()
    return seller, rows


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    seller = DB.users.find_one({"email": SELLER_EMAIL}) or {}
    before_reminder = seller.get("bank_reminder_sent")
    yield
    if CREATED:
        DB.bookings.delete_many({"id": {"$in": CREATED}})
        DB.notifications.delete_many({"meta.booking_id": {"$in": CREATED}})
        DB.discount_holds.delete_many({"booking_id": {"$in": CREATED}})
    if not before_reminder:
        DB.users.update_one({"email": SELLER_EMAIL}, {"$unset": {"bank_reminder_sent": ""}})


# ---- slots
class TestSampleSlots:
    def test_tutoring_slots(self, rev, samples):
        lid = samples[1]["service"]["id"]
        r = requests.get(f"{API}/listings/{lid}/slots", headers=rev, timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["mode"] == "slots" and d["slot_minutes"] == 60
        assert any(s["available"] for day in d["days"] for s in day["slots"])

    def test_rental_ranges(self, rev, samples):
        r = requests.get(f"{API}/listings/{samples[1]['rental']['id']}/slots", headers=rev, timeout=30)
        assert r.status_code == 200, r.text
        assert r.json()["mode"] == "rental" and isinstance(r.json()["booked_ranges"], list)

    def test_slots_anonymous_visibility(self, samples):
        # Info only: slots of hidden sample listings are reachable without auth (times only)
        r = requests.get(f"{API}/listings/{samples[1]['service']['id']}/slots", timeout=30)
        print("anonymous slots status:", r.status_code)
        assert r.status_code in (200, 404)

    def test_listing_detail_visible_to_reviewer(self, rev, samples):
        r = requests.get(f"{API}/listings/{samples[1]['service']['id']}", headers=rev, timeout=30)
        assert r.status_code == 200 and r.json()["status"] == "reviewer_demo"


# ---- demo booking side effects
def _assert_demo_paid(b, seller_id):
    assert b["payment_status"] == "paid", b["payment_status"]
    assert b["status"] == "confirmed"
    assert b["payout_status"] == "none"
    assert not b.get("auto_release_at")
    assert int(b.get("discount_cents") or 0) == 0
    raw = DB.bookings.find_one({"id": b["id"]})
    assert "receipt_sent_at" not in raw
    bank = DB.notifications.count_documents({"user_id": seller_id, "title": {"$regex": "bank details"}})
    assert bank == 0, "Sample Seller got a bank-details notification"
    assert not (DB.users.find_one({"id": seller_id}) or {}).get("bank_reminder_sent")


class TestDemoBookingFlow:
    def test_tutoring_booking_paid_no_side_effects(self, rev, samples):
        seller, rows = samples
        lid = rows["service"]["id"]
        days = requests.get(f"{API}/listings/{lid}/slots", headers=rev, timeout=30).json()["days"]
        slot = next(s["at"] for d in days for s in d["slots"] if s["available"])
        r = requests.post(f"{API}/bookings", headers=rev, json={"listing_id": lid, "scheduled_at": slot, "notes": "TEST_it21"}, timeout=30)
        assert r.status_code == 200, r.text
        b = r.json()
        CREATED.append(b["id"])
        assert b["status"] == "accepted" and b["reviewer_demo"] is True
        # discount quote shown on the checkout sheet for a demo booking
        q = requests.get(f"{API}/bookings/{b['id']}/discount", headers=rev, timeout=30)
        print("demo discount quote:", q.status_code, q.text[:200])
        # slot now taken
        days2 = requests.get(f"{API}/listings/{lid}/slots", headers=rev, timeout=30).json()["days"]
        assert not any(s["at"] == slot and s["available"] for d in days2 for s in d["slots"])
        p = requests.post(f"{API}/bookings/{b['id']}/payment-sheet", headers=rev, json={}, timeout=30)
        assert p.status_code == 200 and p.json().get("demo") is True, p.text
        g = requests.get(f"{API}/bookings/{b['id']}", headers=rev, timeout=30)
        assert g.status_code == 200
        _assert_demo_paid(g.json(), seller["id"])
        steps = [t["step"] for t in g.json().get("timeline", [])]
        print("timeline:", steps)

    def test_rental_booking_paid_and_range_blocked(self, rev, samples):
        seller, rows = samples
        lid = rows["rental"]["id"]
        start = (date.today() + timedelta(days=20)).isoformat()
        end = (date.today() + timedelta(days=24)).isoformat()
        r = requests.post(f"{API}/bookings", headers=rev, json={"listing_id": lid, "start_date": start, "end_date": end}, timeout=30)
        assert r.status_code == 200, r.text
        b = r.json()
        CREATED.append(b["id"])
        p = requests.post(f"{API}/bookings/{b['id']}/checkout", headers=rev, json={}, timeout=30)
        assert p.status_code == 200 and p.json().get("demo") is True, p.text
        _assert_demo_paid(requests.get(f"{API}/bookings/{b['id']}", headers=rev, timeout=30).json(), seller["id"])
        ranges = requests.get(f"{API}/listings/{lid}/slots", headers=rev, timeout=30).json()["booked_ranges"]
        assert {"start": start, "end": end} in ranges
        clash = requests.post(f"{API}/bookings", headers=rev, json={"listing_id": lid, "start_date": start, "end_date": end}, timeout=30)
        assert clash.status_code == 409

    def test_pay_twice_idempotent(self, rev):
        if not CREATED:
            pytest.skip("no booking")
        p = requests.post(f"{API}/bookings/{CREATED[0]}/payment-sheet", headers=rev, json={}, timeout=30)
        assert p.status_code == 200 and p.json().get("demo") is True
        assert DB.bookings.find_one({"id": CREATED[0]})["payment_status"] == "paid"


# ---- legal date
class TestLegalDate:
    @pytest.mark.parametrize("page", ["terms", "privacy"])
    def test_updated(self, page):
        r = requests.get(f"{API}/legal/{page}", timeout=30)
        assert r.status_code == 200 and "Last updated: November 2026" in r.text
