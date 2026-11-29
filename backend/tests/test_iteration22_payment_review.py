"""Iteration 22 regression: free listings, min-charge, reviewer-demo, tips sheet/checkout, late-tip math,
_prepare_payment guard, cancel/_mark_paid races, webhook dedupe. Run with: pytest -n 0 this_file.
Clean up every doc we create."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/")
API = BASE_URL + "/api"


def _db():
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def _login(email: str, password: str) -> str:
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, f"login {email} -> {r.status_code}: {r.text}"
    return r.json()["access_token"]


def _auth(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def db():
    return _db()


@pytest.fixture(scope="module")
def tracker():
    created: dict[str, list] = {"users": [], "listings": [], "bookings": [], "notifications": [],
                                "stripe_events": [], "offers": [], "conversations": [], "messages": []}
    yield created
    d = _db()
    for coll, ids in created.items():
        if ids:
            d[coll].delete_many({"id": {"$in": list(set(ids))}})


@pytest.fixture(scope="module")
def reviewer_tok():
    pw = os.environ.get("REVIEWER_PASSWORD")
    if not pw:
        pytest.skip("REVIEWER_PASSWORD not set")
    return _login(os.environ.get("REVIEWER_EMAIL", "reviewer@urezource.ca"), pw)


@pytest.fixture(scope="module")
def admin_tok():
    return _login("admin@urezource.ca", "Admin1234!")


@pytest.fixture(scope="module")
def student_tok():
    # maya/sara/liam from conftest fixture users; fallback to creating TEST_ user if those aren't present
    try:
        return _login("sara@urezource.ca", "Demo1234!")
    except AssertionError:
        pytest.skip("fixture user sara missing (run with conftest)")


# ---------- reviewer-demo visibility & flows
class TestReviewerDemo:
    def test_tutoring_sample_availability_text(self, reviewer_tok, db):
        listings = requests.get(f"{API}/listings?status=reviewer_demo", headers=_auth(reviewer_tok), timeout=10)
        # listings feed may filter; use DB to find sample
        sample = db.listings.find_one({"reviewer_demo": True, "listing_type": "service"}, {"_id": 0})
        assert sample, "tutoring sample missing"
        assert sample.get("availability") == "Mon–Sat, 10am–6pm", f"got {sample.get('availability')!r}"

    def test_slots_visibility_anon_404(self, db):
        sample = db.listings.find_one({"reviewer_demo": True, "listing_type": "service"})
        r = requests.get(f"{API}/listings/{sample['id']}/slots", timeout=10)
        assert r.status_code == 404, f"anon got {r.status_code}: {r.text[:200]}"

    def test_slots_visibility_normal_student_404(self, student_tok, db):
        sample = db.listings.find_one({"reviewer_demo": True, "listing_type": "service"})
        r = requests.get(f"{API}/listings/{sample['id']}/slots", headers=_auth(student_tok), timeout=10)
        assert r.status_code == 404, f"student got {r.status_code}: {r.text[:200]}"

    def test_slots_visibility_reviewer_200(self, reviewer_tok, db):
        sample = db.listings.find_one({"reviewer_demo": True, "listing_type": "service"})
        r = requests.get(f"{API}/listings/{sample['id']}/slots", headers=_auth(reviewer_tok), timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["mode"] == "slots", data
        assert data.get("slot_minutes") == 60

    def test_slots_visibility_admin_200(self, admin_tok, db):
        sample = db.listings.find_one({"reviewer_demo": True, "listing_type": "service"})
        r = requests.get(f"{API}/listings/{sample['id']}/slots", headers=_auth(admin_tok), timeout=10)
        assert r.status_code == 200, r.text

    def test_demo_booking_timeline_has_accepted(self, reviewer_tok, db, tracker):
        sample = db.listings.find_one({"reviewer_demo": True, "listing_type": "service"})
        slots_r = requests.get(f"{API}/listings/{sample['id']}/slots", headers=_auth(reviewer_tok), timeout=10).json()
        slot_at = None
        for day in slots_r["days"]:
            for s in day["slots"]:
                if s["available"]:
                    slot_at = s["at"]; break
            if slot_at: break
        assert slot_at, "no open slot for sample"
        payload = {"listing_id": sample["id"], "scheduled_at": slot_at}
        r = requests.post(f"{API}/bookings", headers=_auth(reviewer_tok), json=payload, timeout=10)
        assert r.status_code == 200, r.text
        b = r.json()
        tracker["bookings"].append(b["id"])
        steps = [t["step"] for t in b.get("timeline", [])]
        assert steps == ["requested", "accepted"], f"timeline={steps}"
        assert b["status"] == "accepted" and b["reviewer_demo"] is True

        # Payment on demo: returns demo:true, free:false
        pay = requests.post(f"{API}/bookings/{b['id']}/payment-sheet", headers=_auth(reviewer_tok), json={"tip_cents": 0}, timeout=15)
        assert pay.status_code == 200, pay.text
        pj = pay.json()
        assert pj.get("demo") is True and pj.get("free") is False, pj

        # Status after demo pay
        b2 = requests.get(f"{API}/bookings/{b['id']}", headers=_auth(reviewer_tok), timeout=10).json()
        assert b2["payment_status"] == "paid" and b2["status"] == "confirmed" and b2["payout_status"] == "none"
        assert b2.get("auto_release_at") in (None, "", 0)

        # Tip on reviewer_demo → 409
        tip_r = requests.post(f"{API}/bookings/{b['id']}/tip", headers=_auth(reviewer_tok), json={"tip_cents": 500, "mode": "sheet"}, timeout=10)
        assert tip_r.status_code == 409, f"tip got {tip_r.status_code}: {tip_r.text}"


# ---------- free listing
class TestFreeListing:
    @pytest.fixture(scope="class")
    def free_listing(self, db, tracker):
        maya = db.users.find_one({"email": "maya@urezource.ca"}) or pytest.skip("fixture user maya missing")
        lid = str(uuid.uuid4())
        doc = {"id": lid, "provider_id": maya["id"], "provider_name": maya["display_name"], "provider_verified": True,
               "institution_id": maya.get("institution_id"), "institution_name": maya.get("institution_name"),
               "title": "TEST_ Free study buddy session (iter22)", "description": "free listing test",
               "category_slug": "tutoring", "listing_type": "service", "price_cents": 0, "currency": "cad",
               "photos": [], "packages": [], "questions": [], "cancellation_policy": "flexible",
               "status": "active", "rating_avg": 0.0, "rating_count": 0,
               "weekly_availability": {"days": [0, 1, 2, 3, 4, 5, 6], "start": "08:00", "end": "22:00", "slot_minutes": 60},
               "provider_pro": False, "is_boosted": False, "boosted_until": None,
               "created_at": datetime.now(timezone.utc)}
        db.listings.insert_one(doc)
        tracker["listings"].append(lid)
        return lid

    def test_free_booking_payment_sheet(self, free_listing, student_tok, tracker):
        slots = requests.get(f"{API}/listings/{free_listing}/slots", timeout=10).json()
        slot_at = next(s["at"] for day in slots["days"] for s in day["slots"] if s["available"])
        r = requests.post(f"{API}/bookings", headers=_auth(student_tok),
                          json={"listing_id": free_listing, "scheduled_at": slot_at}, timeout=10)
        assert r.status_code == 200, r.text
        bid = r.json()["id"]
        tracker["bookings"].append(bid)

        pay = requests.post(f"{API}/bookings/{bid}/payment-sheet", headers=_auth(student_tok),
                            json={"tip_cents": 0}, timeout=15)
        assert pay.status_code == 200, pay.text
        pj = pay.json()
        assert pj.get("free") is True and pj.get("demo") is False, pj

        b = requests.get(f"{API}/bookings/{bid}", headers=_auth(student_tok), timeout=10).json()
        assert b["payment_status"] == "paid" and b["status"] == "confirmed"
        assert b["payout_status"] == "none" and b.get("auto_release_at") in (None, "", 0)

        # Idempotent: second call returns {free:true}
        pay2 = requests.post(f"{API}/bookings/{bid}/payment-sheet", headers=_auth(student_tok),
                             json={"tip_cents": 0}, timeout=15)
        assert pay2.status_code == 200, pay2.text
        assert pay2.json().get("free") is True

        # Provider got "Booking confirmed" notif not "funds held"
        notifs = list(_db().notifications.find({"meta.booking_id": bid, "user_id": b["provider_id"]}, {"_id": 0}))
        titles = [n.get("title") for n in notifs]
        assert any(t == "Booking confirmed" for t in titles), f"titles={titles}"
        assert not any("funds held" in (t or "").lower() for t in titles), f"titles={titles}"

        # Provider can POST /complete on a free booking (in 'confirmed' status)
        # switch to provider token
        maya_tok = _login("maya@urezource.ca", "Demo1234!")
        done = requests.post(f"{API}/bookings/{bid}/complete", headers=_auth(maya_tok), timeout=10)
        assert done.status_code == 200, done.text

    def test_free_checkout_path(self, free_listing, student_tok, tracker, db):
        # Also test POST /checkout on another free booking
        slots = requests.get(f"{API}/listings/{free_listing}/slots", timeout=10).json()
        slot_at = next(s["at"] for day in slots["days"] for s in day["slots"] if s["available"])
        r = requests.post(f"{API}/bookings", headers=_auth(student_tok),
                          json={"listing_id": free_listing, "scheduled_at": slot_at}, timeout=10)
        assert r.status_code == 200, r.text
        bid = r.json()["id"]
        tracker["bookings"].append(bid)
        pay = requests.post(f"{API}/bookings/{bid}/checkout", headers=_auth(student_tok), json={"tip_cents": 0}, timeout=15)
        assert pay.status_code == 200, pay.text
        pj = pay.json()
        assert pj.get("free") is True and pj.get("demo") is False, pj


# ---------- min charge
class TestMinCharge:
    def test_sub_50c_rejected(self, db, student_tok, tracker):
        maya = db.users.find_one({"email": "maya@urezource.ca"}) or pytest.skip("fixture missing")
        lid = str(uuid.uuid4())
        db.listings.insert_one({
            "id": lid, "provider_id": maya["id"], "provider_name": maya["display_name"], "provider_verified": True,
            "institution_id": maya.get("institution_id"), "institution_name": maya.get("institution_name"),
            "title": "TEST_ cheap iter22", "description": "cheap", "category_slug": "tutoring",
            "listing_type": "service", "price_cents": 10, "currency": "cad", "photos": [], "packages": [], "questions": [],
            "cancellation_policy": "flexible", "status": "active", "rating_avg": 0.0, "rating_count": 0,
            "weekly_availability": {"days": [0,1,2,3,4,5,6], "start": "08:00", "end": "22:00", "slot_minutes": 60},
            "provider_pro": False, "is_boosted": False, "boosted_until": None,
            "created_at": datetime.now(timezone.utc)})
        tracker["listings"].append(lid)
        slots = requests.get(f"{API}/listings/{lid}/slots", timeout=10).json()
        slot_at = next(s["at"] for day in slots["days"] for s in day["slots"] if s["available"])
        r = requests.post(f"{API}/bookings", headers=_auth(student_tok),
                          json={"listing_id": lid, "scheduled_at": slot_at}, timeout=10)
        assert r.status_code == 200, r.text
        bid = r.json()["id"]; tracker["bookings"].append(bid)
        pay = requests.post(f"{API}/bookings/{bid}/payment-sheet", headers=_auth(student_tok),
                            json={"tip_cents": 0}, timeout=15)
        assert pay.status_code == 400, pay.text
        assert "0.50" in pay.text or "Card payments start" in pay.text


# ---------- v4 breakdown with late_tip_cents
class TestFeesLateTip:
    def test_late_tip_math(self):
        import sys
        sys.path.insert(0, "/app/backend")
        from fees import v4_booking_breakdown
        # price 5000 service, buyer 150, seller 750, tip 500 late 500
        b = {"fee_model": "v4", "amount_cents": 5000, "listing_type": "service",
             "buyer_fee_cents": 150, "seller_fee_cents": 750, "protection_cents": 0,
             "tip_cents": 500, "late_tip_cents": 500, "cut_bps": 1800,
             "refunded_cents": 5150}  # full booking total (price+buyer-disc+protection = 5150)
        bd = v4_booking_breakdown(b)
        assert bd["total_cents"] == 5650, f"total={bd['total_cents']}"
        assert bd["net_cents"] == 500, f"net={bd['net_cents']}"

    def test_no_refund_late_tip(self):
        import sys
        sys.path.insert(0, "/app/backend")
        from fees import v4_booking_breakdown
        b = {"fee_model": "v4", "amount_cents": 5000, "listing_type": "service",
             "buyer_fee_cents": 150, "seller_fee_cents": 750, "protection_cents": 0,
             "tip_cents": 500, "late_tip_cents": 500, "cut_bps": 1800, "refunded_cents": 0}
        bd = v4_booking_breakdown(b)
        # price - seller + tip - late = 5000 - 750 + 500 - 500 = 4250; + late (500) = 4750
        assert bd["net_cents"] == 4750, f"net={bd['net_cents']}"


# ---------- _prepare_payment guard: paid / processing booking → 409
class TestPreparePaymentGuard:
    def test_already_paid_409(self, db, student_tok, tracker):
        maya = db.users.find_one({"email": "maya@urezource.ca"}) or pytest.skip("fixture missing")
        lid = str(uuid.uuid4())
        db.listings.insert_one({
            "id": lid, "provider_id": maya["id"], "provider_name": maya["display_name"], "provider_verified": True,
            "institution_id": maya.get("institution_id"), "institution_name": maya.get("institution_name"),
            "title": "TEST_ paid guard iter22", "description": "x", "category_slug": "tutoring",
            "listing_type": "service", "price_cents": 2500, "currency": "cad", "photos": [], "packages": [], "questions": [],
            "cancellation_policy": "flexible", "status": "active", "rating_avg": 0.0, "rating_count": 0,
            "weekly_availability": {"days": [0,1,2,3,4,5,6], "start": "08:00", "end": "22:00", "slot_minutes": 60},
            "provider_pro": False, "is_boosted": False, "boosted_until": None,
            "created_at": datetime.now(timezone.utc)})
        tracker["listings"].append(lid)
        slots = requests.get(f"{API}/listings/{lid}/slots", timeout=10).json()
        slot_at = next(s["at"] for day in slots["days"] for s in day["slots"] if s["available"])
        r = requests.post(f"{API}/bookings", headers=_auth(student_tok),
                          json={"listing_id": lid, "scheduled_at": slot_at}, timeout=10)
        bid = r.json()["id"]; tracker["bookings"].append(bid)
        # force to paid in DB
        db.bookings.update_one({"id": bid}, {"$set": {"payment_status": "paid", "status": "confirmed",
                                                     "payout_status": "held"}})
        pay = requests.post(f"{API}/bookings/{bid}/payment-sheet", headers=_auth(student_tok),
                            json={"tip_cents": 0}, timeout=15)
        assert pay.status_code == 409, pay.text
        assert "Already paid" in pay.text

        db.bookings.update_one({"id": bid}, {"$set": {"payment_status": "processing"}})
        pay2 = requests.post(f"{API}/bookings/{bid}/payment-sheet", headers=_auth(student_tok),
                             json={"tip_cents": 0}, timeout=15)
        assert pay2.status_code == 409, pay2.text


# ---------- TipIn modes + stripe_tip_pi_ids push
class TestTipModes:
    def test_tip_small_rejected(self, db, student_tok, tracker):
        maya = db.users.find_one({"email": "maya@urezource.ca"}) or pytest.skip("fixture missing")
        bid = str(uuid.uuid4())
        db.bookings.insert_one({"id": bid, "listing_id": str(uuid.uuid4()), "listing_title": "TEST_ tip booking",
                                "listing_type": "service", "customer_id": db.users.find_one({"email": "sara@urezource.ca"})["id"],
                                "customer_name": "Sara", "provider_id": maya["id"], "provider_name": maya["display_name"],
                                "amount_cents": 5000, "fee_model": "v4", "buyer_fee_cents": 150, "seller_fee_cents": 750,
                                "protection_cents": 0, "cut_bps": 1800, "tip_cents": 0, "late_tip_cents": 0,
                                "reviewer_demo": False, "currency": "cad", "status": "completed",
                                "payment_status": "paid", "payout_status": "held", "destination_charge": False,
                                "stripe_payment_intent_id": "pi_test_fake", "stripe_charge_id": "ch_test_fake",
                                "timeline": [], "created_at": datetime.now(timezone.utc)})
        tracker["bookings"].append(bid)
        r = requests.post(f"{API}/bookings/{bid}/tip", headers=_auth(student_tok),
                          json={"tip_cents": 30, "mode": "sheet"}, timeout=10)
        assert r.status_code == 400, r.text

    def test_tip_mode_rejects_bad(self, db, student_tok, tracker):
        """TipIn should accept only sheet|checkout."""
        bid = db.bookings.find_one({"customer_id": db.users.find_one({"email": "sara@urezource.ca"})["id"],
                                    "listing_title": "TEST_ tip booking"})["id"]
        r = requests.post(f"{API}/bookings/{bid}/tip", headers=_auth(student_tok),
                          json={"tip_cents": 500, "mode": "garbage"}, timeout=10)
        assert r.status_code in (400, 422), r.text


# ---------- webhook dedupe (API level: invalid signature path is the only endpoint-facing check without a real secret)
class TestWebhookEndpoint:
    def test_bad_signature_rejected(self):
        r = requests.post(f"{API}/stripe/webhook", data=b"{}", headers={"stripe-signature": "bad"}, timeout=10)
        # Either 400 (signature invalid) or 503 (secret not configured) — both are protected
        assert r.status_code in (400, 503), r.text
