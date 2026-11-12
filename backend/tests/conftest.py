"""Test isolation: the live database has no demo accounts any more, so the suite creates its own
(pre-verified) fixture users at the start and removes EVERYTHING the run created when it ends."""
import os

import pytest
from pymongo import MongoClient
from pwdlib import PasswordHash
from datetime import datetime, timedelta, timezone
import re
import time
import uuid

# Fee model v3 (eBay-style tiers) math was replaced by v4 (category rates, buyer 3% service fee) — covered in iteration18.
SUPERSEDED = ("test_iteration12_revenue_profiles.py::TestFees::", "test_iteration12_revenue_profiles.py::TestBookingFee::",
              "test_iteration16_payouts_verify_signup.py::TestFeesV3::")


# These need Stripe to be UNconfigured (placeholder key / demo mock-pay); the env now has a real Stripe test key.
NEEDS_NO_STRIPE = ("test_iteration2_features.py::TestStripeConnectDegraded::", "test_iteration8_features.py::TestBookingReceipt::")


# Outdated by later product decisions (kept for history; the behaviour is covered by newer suites):
OUTDATED = {
    "test_iteration13_promos_discounts.py::TestDiscountQuote::": "v2 discount caps; v4 cap covered in iteration18",
    "test_iteration13_promos_discounts.py::TestCheckoutAndPaid::": "v2 single-line checkout; v4 line items covered in iteration18",
    "test_iteration16_payouts_verify_signup.py::TestBookingCheckout::": "checkout now requires a payout-ready seller (iteration18)",
    "test_iteration16_payouts_verify_signup.py::TestConnect::": "fake fixture accounts can't call real Stripe Connect",
    "test_iteration17_verify_payout_fixes.py::TestVerifyStartLimit::test_client_key_trusts_leftmost_xff": "client_key deliberately uses the ingress-added (rightmost) IP",
    "test_iteration3_features.py::TestBookingCreatesNotification::": "services now need an open time slot",
    "test_iteration8_features.py::TestRegression::test_booking_create_only": "services now need an open time slot",
    "test_iteration3_features.py::TestNotificationPreferences::test_disable_notify_bookings_suppresses_notif": "services now need an open time slot",
    "test_iteration5_features.py::TestJevReviewSpam::": "relies on demo mock-pay (disabled with a real Stripe key)",
    "test_iteration5_features.py::TestBookingsAndProfile::test_cancel_paid_refund": "relies on demo mock-pay (disabled with a real Stripe key)",
    "test_iteration5_features.py::TestBookingsAndProfile::test_cancel_completed_409": "relies on demo mock-pay (disabled with a real Stripe key)",
}


def pytest_collection_modifyitems(config, items):
    for it in items:
        why = next((r for k, r in OUTDATED.items() if k in it.nodeid), None)
        if why:
            it.add_marker(pytest.mark.skip(reason=why))
        if any(s in it.nodeid for s in NEEDS_NO_STRIPE):
            it.add_marker(pytest.mark.skip(reason="needs Stripe unconfigured; a real Stripe test key is set"))
        if any(s in it.nodeid for s in SUPERSEDED):
            it.add_marker(pytest.mark.skip(reason="v3 fee math superseded by fees v4 (test_iteration18_fees_v4_pro_boost.py)"))

FIXTURE_USERS = [
    ("maya@urezource.ca", "Maya Chen", "rezourcing", "University of Toronto", "+14165550101"),
    ("liam@urezource.ca", "Liam Patel", "rezourceful", "McGill University", "+15145550102"),
    ("sara@urezource.ca", "Sara Okonkwo", "rezourcer", "University of Toronto", "+14165550103"),
]


# v4: paid listings/bookings need a payout-ready seller. Fixture users and auto-verified signups get a FAKE payout
# account so older suites keep working (real Stripe rejects it as a destination → tests that need real checkout fake Stripe).
READY = {"stripe_account_id": "acct_fake_pytest", "stripe_dashboard_none": True, "stripe_transfers_active": True, "payout_schedule_manual": True}


FIXTURE_LISTINGS = [("270b2ac1-f527-46d6-8202-b10da829d9bf", "Calculus I tutoring (fixture)", 2500),
                    ("f3862934-f9dd-4894-bb1f-65195a6e1d8c", "MCAT Tutoring — 99th percentile", 4500)]


def _db():
    url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    return MongoClient(url)[os.environ.get("DB_NAME", "urezource_db")]


VERIFY_CLASSES = ("TestSignupVerify", "TestPendingPhone", "TestVerifyStartLimit")
_AUTO = {"on": True, "retry": True}


@pytest.fixture(scope="session", autouse=True)
def auto_verify_patch():
    """Older suites sign up fresh users (also in module fixtures) and expect them to be usable straight away. The app now
    requires the school-email/phone code first, so a successful sign-up is marked verified (+ fake payout-ready).
    Installed for the whole session so module-scoped fixtures are covered; the verification suites switch it off."""
    import requests
    db = _db()
    orig = requests.Session.request

    def patched(self, method, url, *a, **kw):
        r = orig(self, method, url, *a, **kw)
        if r.status_code == 429 and _AUTO["retry"] and re.search(r"/api/auth/(signup|login)$", str(url).rstrip("/")):
            time.sleep(61)  # per-IP credential rate limit (30/min) — the full suite signs up many users
            r = orig(self, method, url, *a, **kw)
        if _AUTO["on"] and method.upper() == "POST" and str(url).rstrip("/").endswith("/api/auth/signup") and r.status_code == 200:
            u = r.json().get("user") or {}
            doc = db.users.find_one({"id": u.get("id")}) or {}
            upd = {"contact_verified": True, **READY}
            if doc.get("pending_phone") and not db.users.find_one({"phone": doc["pending_phone"]}):
                upd["phone"] = doc["pending_phone"]
            db.users.update_one({"id": u.get("id")}, {"$set": upd})
        return r

    requests.Session.request = patched
    yield
    requests.Session.request = orig


@pytest.fixture(autouse=True)
def auto_verify_signups(request):
    name = request.cls.__name__ if request.cls else request.node.name
    _AUTO["on"] = not (request.cls is not None and name in VERIFY_CLASSES)
    _AUTO["retry"] = not re.search(r"Brute|Limit|Rate", name)
    yield
    _AUTO["on"], _AUTO["retry"] = True, True


@pytest.fixture(scope="session", autouse=True)
def isolated_fixture_data():
    db = _db()
    before = {c: set(d["_id"] for d in db[c].find({}, {"_id": 1})) for c in db.list_collection_names()}
    ph = PasswordHash.recommended()
    for email, name, mode, school, phone in FIXTURE_USERS:
        db.users.delete_many({"email": email})
        inst = db.institutions.find_one({"name": school}) or {}
        db.users.insert_one({
            "id": str(uuid.uuid4()), "email": email, "hashed_password": ph.hash("Demo1234!"), "display_name": name,
            "role": "user", "role_mode": mode, "institution_id": inst.get("id"), "institution_name": inst.get("name"),
            "school_email": email, "phone": phone, "contact_verified": True, "verified_school": True,
            "verified_school_email": email, "auth_providers": ["password"], "theme": "system",
            "notify_bookings": True, "notify_messages": True, "notify_marketing": False,
            "created_at": datetime.now(timezone.utc) - timedelta(days=60),  # past the new-account limits
            **READY,
        })
    # Hard-coded seed listings older suites book (removed by the clean-slate wipe): recreate them for maya.
    maya = db.users.find_one({"email": "maya@urezource.ca"})
    for lid, title, price in FIXTURE_LISTINGS:
        if not db.listings.find_one({"id": lid}):
            db.listings.insert_one({
                "id": lid, "provider_id": maya["id"], "provider_name": maya["display_name"], "provider_verified": True,
                "institution_id": maya.get("institution_id"), "institution_name": maya.get("institution_name"),
                "title": title, "description": "Fixture listing for the pytest suite", "category_slug": "tutoring",
                "listing_type": "service", "price_cents": price, "currency": "cad", "photos": [], "packages": [], "questions": [],
                "cancellation_policy": "flexible", "status": "active", "rating_avg": 0.0, "rating_count": 0,
                "weekly_availability": {"days": [0, 1, 2, 3, 4, 5, 6], "start": "08:00", "end": "22:00", "slot_minutes": 60},
                "provider_pro": False, "is_boosted": False, "boosted_until": None, "created_at": datetime.now(timezone.utc),
            })
    for code, kind, value in (("WELCOME15", "percent", 15), ("FIVEOFF", "fixed", 500)):
        if not db.promo_codes.find_one({"code": code}):
            db.promo_codes.insert_one({"id": str(uuid.uuid4()), "code": code, "kind": kind, "value": value, "active": True,
                                       "uses": 0, "created_at": datetime.now(timezone.utc)})
    yield
    if os.environ.get("KEEP_TEST_DATA") == "1":
        return
    for c in db.list_collection_names():
        keep = before.get(c, set())
        ids = [d["_id"] for d in db[c].find({}, {"_id": 1}) if d["_id"] not in keep]
        if ids:
            db[c].delete_many({"_id": {"$in": ids}})
