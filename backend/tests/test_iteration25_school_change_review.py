"""Iteration 25: change school email (badge kept until confirmed), admin school review queue (approve whole domain),
Stripe connect status needs_more. Users are inserted directly into Mongo (TEST_ prefix) and removed by id at the end."""
import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient
from pwdlib import PasswordHash

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", os.environ.get("EXPO_BACKEND_URL", "")).rstrip("/")
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
PH = PasswordHash.recommended()
PW = "Test1234!"
RUN = uuid.uuid4().hex[:6]
NEW_DOMAIN = f"newcollege{RUN}.ca"
CREATED = {"users": [], "listings": []}


def _now():
    return datetime.now(timezone.utc)


def make_user(tag, **extra):
    uid = str(uuid.uuid4())
    email = f"test_{tag}_{RUN}@urezource.ca"
    DB.users.insert_one({
        "id": uid, "email": email, "hashed_password": PH.hash(PW), "display_name": f"TEST_{tag}",
        "role": "user", "role_mode": "rezourceful", "auth_providers": ["password"], "theme": "system", "status": "active",
        "contact_verified": True, "created_at": _now() - timedelta(days=60), **extra,
    })
    CREATED["users"].append(uid)
    return uid, email


def login(email, pw=PW):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def put_code(uid, email, code="123456"):
    DB.verify_codes.update_one({"user_id": uid}, {"$set": {"user_id": uid, "school_email": email, "code": code,
                               "expires_at": _now() + timedelta(minutes=15), "created_at": _now() - timedelta(minutes=2), "attempts": 0}}, upsert=True)


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    DB.users.delete_many({"id": {"$in": CREATED["users"]}})
    DB.listings.delete_many({"id": {"$in": CREATED["listings"]}})
    DB.verify_codes.delete_many({"user_id": {"$in": CREATED["users"]}})
    DB.signup_codes.delete_many({"user_id": {"$in": CREATED["users"]}})
    DB.notifications.delete_many({"user_id": {"$in": CREATED["users"]}})
    DB.approved_school_domains.delete_many({"domain": NEW_DOMAIN})


@pytest.fixture(scope="module")
def admin_h():
    return login("admin@urezource.ca", "Admin1234!")


# ---------------- send-code validation
class TestSendCode:
    def test_gmail_rejected(self):
        uid, em = make_user("sc1", school_email=f"a{RUN}@mail.utoronto.ca", school_email_verified=True, verified_school=True,
                            verified_school_email=f"a{RUN}@mail.utoronto.ca")
        r = requests.post(f"{BASE_URL}/api/verify/send-code", json={"school_email": f"x{RUN}@gmail.com"}, headers=login(em))
        assert r.status_code == 400, r.text

    def test_same_confirmed_email_rejected(self):
        se = f"b{RUN}@mail.utoronto.ca"
        uid, em = make_user("sc2", school_email=se, school_email_verified=True, verified_school=True, verified_school_email=se)
        r = requests.post(f"{BASE_URL}/api/verify/send-code", json={"school_email": se.upper()}, headers=login(em))
        assert r.status_code == 400 and "already" in r.json()["detail"].lower(), r.text

    def test_email_of_other_verified_account_409(self):
        other = f"c{RUN}@mail.utoronto.ca"
        make_user("sc3o", school_email=other, school_email_verified=True, verified_school=True, verified_school_email=other)
        uid, em = make_user("sc3", school_email=f"d{RUN}@mail.utoronto.ca", school_email_verified=True)
        r = requests.post(f"{BASE_URL}/api/verify/send-code", json={"school_email": other}, headers=login(em))
        assert r.status_code == 409, r.text

    def test_unknown_domain_accepted(self):
        uid, em = make_user("sc4", school_email=f"e{RUN}@mail.utoronto.ca", school_email_verified=True)
        r = requests.post(f"{BASE_URL}/api/verify/send-code", json={"school_email": f"name{RUN}@{NEW_DOMAIN}"}, headers=login(em))
        assert r.status_code in (200, 502), r.text  # 502 = email provider unavailable in preview (validation passed)
        if r.status_code == 200:
            assert r.json()["email"] == f"name{RUN}@{NEW_DOMAIN}"


# ---------------- confirm-code (known vs unknown) + review queue + approve
class TestConfirmAndReview:
    def test_confirm_known_domain(self):
        old = f"f{RUN}@{NEW_DOMAIN}"
        uid, em = make_user("cc1", school_email=old, school_email_verified=True, school_pending_review=True, verified_school=False)
        new = f"g{RUN}@mail.utoronto.ca"
        put_code(uid, new)
        r = requests.post(f"{BASE_URL}/api/verify/confirm-code", json={"school_email": new, "code": "123456"}, headers=login(em))
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["verified_school"] is True and u["verified_school_email"] == new and u["school_email"] == new
        assert u["school_email_verified"] is True and u["school_pending_review"] is False
        assert "_id" not in u and "hashed_password" not in u, "confirm-code leaks hashed_password"

    def test_confirm_unknown_domain_keeps_badge(self):
        old = f"h{RUN}@mail.utoronto.ca"
        uid, em = make_user("cc2", school_email=old, school_email_verified=True, verified_school=True, verified_school_email=old)
        lid = str(uuid.uuid4())
        DB.listings.insert_one({"id": lid, "provider_id": uid, "title": "TEST_listing", "status": "paused", "provider_verified": False,
                                "created_at": _now()})
        CREATED["listings"].append(lid)
        TestConfirmAndReview.pending_uid, TestConfirmAndReview.lid = uid, lid
        new = f"i{RUN}@{NEW_DOMAIN}"
        put_code(uid, new)
        r = requests.post(f"{BASE_URL}/api/verify/confirm-code", json={"school_email": new, "code": "123456"}, headers=login(em))
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["school_email"] == new and u["school_pending_review"] is True
        assert u["verified_school"] is True and u["verified_school_email"] == old

    def test_queue_forbidden_for_student(self):
        uid, em = make_user("q1")
        r = requests.get(f"{BASE_URL}/api/admin/school-reviews", headers=login(em))
        assert r.status_code == 403

    def test_queue_groups_domain(self, admin_h):
        make_user("q2", school_email=f"j{RUN}@{NEW_DOMAIN}", school_email_verified=True, school_pending_review=True,
                  verified_school=False, institution_name="TEST_New College")
        r = requests.get(f"{BASE_URL}/api/admin/school-reviews", headers=admin_h)
        assert r.status_code == 200, r.text
        g = next((x for x in r.json() if x["domain"] == NEW_DOMAIN), None)
        assert g, r.json()
        assert g["count"] == 2 and len(g["students"]) == 2 and g["schools"] == ["TEST_New College"]

    def test_approve_requires_admin(self):
        uid, em = make_user("q3")
        r = requests.post(f"{BASE_URL}/api/admin/school-reviews/{NEW_DOMAIN}/approve", headers=login(em))
        assert r.status_code == 403

    def test_approve_domain(self, admin_h):
        r = requests.post(f"{BASE_URL}/api/admin/school-reviews/{NEW_DOMAIN.upper()}/approve", headers=admin_h)
        assert r.status_code == 200, r.text
        assert r.json()["approved"] == 2 and r.json()["domain"] == NEW_DOMAIN
        assert DB.approved_school_domains.find_one({"domain": NEW_DOMAIN})
        u = DB.users.find_one({"id": self.pending_uid})
        assert u["verified_school"] is True and u["verified_school_email"] == u["school_email"] and u["school_pending_review"] is False
        assert DB.listings.find_one({"id": self.lid})["provider_verified"] is True
        assert DB.notifications.find_one({"user_id": self.pending_uid, "kind": "verified"})
        q = requests.get(f"{BASE_URL}/api/admin/school-reviews", headers=admin_h).json()
        assert not any(x["domain"] == NEW_DOMAIN for x in q)

    def test_confirm_after_approval_is_known(self):
        uid, em = make_user("cc3", school_email=f"k{RUN}@mail.utoronto.ca", school_email_verified=True)
        new = f"l{RUN}@{NEW_DOMAIN}"
        put_code(uid, new)
        r = requests.post(f"{BASE_URL}/api/verify/confirm-code", json={"school_email": new, "code": "123456"}, headers=login(em))
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["verified_school"] is True and u["verified_school_email"] == new and u["school_pending_review"] is False

    def test_signup_check_after_approval_is_known(self):
        uid, em = make_user("su1", contact_verified=False, pending_phone=None)
        se = f"m{RUN}@{NEW_DOMAIN}"
        phone = f"+1416{uuid.uuid4().int % 10000000:07d}"
        DB.signup_codes.insert_one({"user_id": uid, "school_email": se, "phone": phone, "channel": "email", "attempts": 0,
                                    "last_sent": _now() - timedelta(minutes=2), "sends": [], "expires_at": _now() + timedelta(minutes=10),
                                    "code_hash": hashlib.sha256(b"123456").hexdigest()})
        r = requests.post(f"{BASE_URL}/api/auth/verify/check", json={"code": "123456"}, headers=login(em))
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["verified_school"] is True and u["school_pending_review"] is False and u["verified_school_email"] == se


# ---------------- Stripe connect status needs_more (real Stripe test mode account)
class TestStripeNeedsMore:
    def test_needs_more_after_onboarding_started(self):
        uid, em = make_user("st1", school_email=f"n{RUN}@mail.utoronto.ca", country="CA")
        h = login(em)
        r = requests.post(f"{BASE_URL}/api/stripe/connect/onboarding", headers=h, timeout=60)
        if r.status_code != 200:
            pytest.skip(f"onboarding unavailable: {r.status_code} {r.text[:200]}")
        assert r.json().get("url", "").startswith("https://")
        s = requests.get(f"{BASE_URL}/api/stripe/connect/status", headers=h, timeout=60)
        assert s.status_code == 200, s.text
        assert s.json()["state"] == "needs_more", s.json()

    def test_not_set_up_without_account(self):
        uid, em = make_user("st2")
        s = requests.get(f"{BASE_URL}/api/stripe/connect/status", headers=login(em))
        assert s.status_code == 200 and s.json()["state"] == "not_set_up"
