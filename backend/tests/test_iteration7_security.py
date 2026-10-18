"""Iteration 7 — Security audit verification (SEC-001..004, brute-force, CORS)."""
from __future__ import annotations

import os
import time
import uuid

import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

MAYA = {"email": "maya@urezource.ca", "password": "Demo1234!"}
LIAM = {"email": "liam@urezource.ca", "password": "Demo1234!"}


# ---------- shared fixtures ----------
@pytest.fixture(scope="module")
def s():
    return requests.Session()


@pytest.fixture(scope="module")
def maya_token(s):
    r = s.post(f"{API}/auth/login", json=MAYA, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def maya_headers(maya_token):
    return {"Authorization": f"Bearer {maya_token}"}


@pytest.fixture(scope="module")
def liam_token(s):
    r = s.post(f"{API}/auth/login", json=LIAM, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def liam_headers(liam_token):
    return {"Authorization": f"Bearer {liam_token}"}


@pytest.fixture(scope="module")
def institutions(s):
    r = s.get(f"{API}/institutions", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list) and len(data) > 0
    return data


# =============================================================
# SEC-001 ReDoS: user-supplied regex terms must be literal + fast
# =============================================================
CATASTROPHIC = "(a+)+$" + "a" * 40 + "!"


class TestRedosSEC001:
    def test_listings_q_catastrophic_is_fast(self, s):
        t = time.monotonic()
        r = s.get(f"{API}/listings", params={"q": CATASTROPHIC}, timeout=5)
        dt = time.monotonic() - t
        assert r.status_code == 200, r.text
        assert dt < 1.0, f"ReDoS: listings q took {dt:.2f}s"
        assert r.json() == [] or isinstance(r.json(), list)  # literal match, no results

    def test_guides_q_catastrophic_is_fast(self, s):
        t = time.monotonic()
        r = s.get(f"{API}/guides", params={"q": CATASTROPHIC}, timeout=5)
        dt = time.monotonic() - t
        assert r.status_code == 200
        assert dt < 1.0, f"ReDoS: guides q took {dt:.2f}s"
        assert isinstance(r.json(), list)

    def test_guides_tag_catastrophic_is_fast(self, s):
        t = time.monotonic()
        r = s.get(f"{API}/guides", params={"tag": CATASTROPHIC}, timeout=5)
        dt = time.monotonic() - t
        assert r.status_code == 200
        assert dt < 1.0, f"ReDoS: guides tag took {dt:.2f}s"

    def test_institutions_q_catastrophic_is_fast(self, s):
        t = time.monotonic()
        r = s.get(f"{API}/institutions", params={"q": CATASTROPHIC}, timeout=5)
        dt = time.monotonic() - t
        assert r.status_code == 200
        assert dt < 1.0, f"ReDoS: institutions q took {dt:.2f}s"

    def test_normal_search_still_works_listings(self, s):
        r = s.get(f"{API}/listings", params={"q": "tutor"}, timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        # Should return at least one from demo seed (there are many tutor-ish listings)
        # Just ensure the endpoint matches literal 'tutor' somewhere
        if data:
            found = any("tutor" in (x.get("title", "") + " " + x.get("description", "")).lower() for x in data)
            assert found, "Expected some listing to contain the term 'tutor'"

    def test_normal_search_still_works_guides(self, s):
        r = s.get(f"{API}/guides", params={"q": "frosh"}, timeout=10)
        assert r.status_code == 200
        assert isinstance(r.json(), list)


# =============================================================
# SEC-002 Verified badge: PATCH /auth/me can't grant verified_school
# =============================================================
class TestVerifiedBadgeSEC002:
    @pytest.fixture(scope="class")
    def throwaway(self, s):
        email = f"TEST_sec002_{uuid.uuid4().hex[:8]}@example.com"
        r = s.post(f"{API}/auth/signup", json={
            "email": email, "password": "Throwaway1234!", "display_name": "SEC002 Throwaway",
            "role_mode": "rezourcer",
        }, timeout=15)
        assert r.status_code == 200, r.text
        return r.json()

    def test_signup_user_not_verified(self, throwaway):
        assert throwaway["user"].get("verified_school") is False

    def test_patch_institution_sets_name_not_verified(self, s, throwaway, institutions):
        token = throwaway["access_token"]
        inst = institutions[0]
        r = s.patch(f"{API}/auth/me", json={"institution_id": inst["id"]},
                    headers={"Authorization": f"Bearer {token}"}, timeout=15)
        assert r.status_code == 200, r.text
        u = r.json()
        assert u.get("institution_id") == inst["id"]
        assert u.get("institution_name") == inst["name"]
        assert u.get("verified_school") is False, "SEC-002 regression: verified_school granted by PATCH /auth/me"

    def test_patch_bogus_institution_404(self, s, throwaway):
        token = throwaway["access_token"]
        r = s.patch(f"{API}/auth/me", json={"institution_id": f"bogus-{uuid.uuid4().hex}"},
                    headers={"Authorization": f"Bearer {token}"}, timeout=15)
        assert r.status_code == 404

    def test_verify_send_code_rejects_demo_domain(self, s, throwaway):
        token = throwaway["access_token"]
        r = s.post(f"{API}/verify/send-code", json={"school_email": "test@example.com"},
                   headers={"Authorization": f"Bearer {token}"}, timeout=15)
        # Should 400 for a non-institutional domain
        assert r.status_code in (400, 404), f"expected 400/404, got {r.status_code}: {r.text}"


# =============================================================
# SEC-003 Stripe webhook: unsigned payload rejected (503) when secret unset
# =============================================================
class TestWebhookSEC003:
    @pytest.fixture(scope="class")
    def booking_id(self, s, maya_headers, liam_headers):
        # Maya books one of Liam's listings
        rl = s.get(f"{API}/listings", params={"q": ""}, timeout=15)
        assert rl.status_code == 200
        # Find any listing not owned by maya
        maya_me = s.get(f"{API}/auth/me", headers=maya_headers, timeout=10).json()
        maya_id = maya_me["id"]
        target = None
        for item in rl.json():
            if item.get("provider_id") != maya_id and item.get("status") == "active":
                target = item
                break
        if not target:
            pytest.skip("No non-maya listing to book")
        r = s.post(f"{API}/bookings", json={
            "listing_id": target["id"], "message": "SEC-003 test",
            "scheduled_at": "2030-01-01T10:00:00Z",
        }, headers=maya_headers, timeout=15)
        assert r.status_code in (200, 201), r.text
        bid = r.json()["id"]
        return bid

    def test_webhook_unsigned_returns_503(self, s, booking_id):
        before = s.get(f"{API}/bookings/{booking_id}",
                       headers={"Authorization": s.cookies.get("x", "")},
                       timeout=10)
        payload = {
            "type": "checkout.session.completed",
            "data": {"object": {"payment_status": "paid", "metadata": {"booking_id": booking_id}}},
        }
        r = s.post(f"{API}/stripe/webhook", json=payload, timeout=10)
        assert r.status_code == 503, f"SEC-003 regression — expected 503, got {r.status_code}: {r.text}"

    def test_webhook_did_not_change_booking(self, s, maya_headers, booking_id):
        r = s.get(f"{API}/bookings/{booking_id}", headers=maya_headers, timeout=10)
        assert r.status_code == 200
        b = r.json()
        assert b.get("payment_status") != "paid", "SEC-003 regression — unsigned webhook mutated booking"

    def test_demo_pay_still_works(self, s, maya_headers, booking_id):
        r = s.post(f"{API}/bookings/{booking_id}/pay", headers=maya_headers, timeout=15)
        # Stripe keys are placeholders in this env -> demo pay allowed
        assert r.status_code == 200, r.text
        assert r.json().get("payment_status") == "paid"


# =============================================================
# SEC-004 Email PII in guide co-authors
# =============================================================
class TestGuideEmailPIISEC004:
    @pytest.fixture(scope="class")
    def group_guide(self, s, maya_headers):
        # Create a fresh group guide with Liam as co-author
        r = s.post(f"{API}/guides", json={
            "title": f"TEST_sec004_group_guide_{uuid.uuid4().hex[:6]}",
            "body": "Testing co-author email privacy. " * 5,
            "tags": ["test", "group"],
            "co_author_emails": [LIAM["email"]],
        }, headers=maya_headers, timeout=20)
        assert r.status_code == 200, r.text
        g = r.json()
        assert any(c.get("id") for c in g.get("co_authors", [])), "No co_author added"
        return g

    def test_create_response_includes_email_for_author(self, group_guide):
        emails = [c.get("email") for c in group_guide.get("co_authors", [])]
        assert any(e == LIAM["email"] for e in emails), \
            "Author should see co_author emails in POST /guides response"

    def test_anon_list_guides_no_email(self, s, group_guide):
        r = s.get(f"{API}/guides", timeout=15)
        assert r.status_code == 200
        for g in r.json():
            for c in g.get("co_authors", []) or []:
                assert "email" not in c, f"SEC-004 regression: email leaked in list for guide {g.get('id')}"

    def test_anon_get_guide_no_email(self, s, group_guide):
        r = s.get(f"{API}/guides/{group_guide['id']}", timeout=15)
        assert r.status_code == 200
        for c in r.json().get("co_authors", []) or []:
            assert "email" not in c, "SEC-004 regression: anonymous detail leaks co-author email"

    def test_users_endpoint_no_email(self, s, group_guide, liam_headers):
        liam = s.get(f"{API}/auth/me", headers=liam_headers, timeout=10).json()
        r = s.get(f"{API}/users/{liam['id']}", timeout=15)
        assert r.status_code == 200
        for g in r.json().get("guides", []) or []:
            for c in g.get("co_authors", []) or []:
                assert "email" not in c, "SEC-004 regression: /users/{id} leaks co-author email"

    def test_author_sees_email_on_detail(self, s, group_guide, maya_headers):
        r = s.get(f"{API}/guides/{group_guide['id']}", headers=maya_headers, timeout=15)
        assert r.status_code == 200
        emails = [c.get("email") for c in r.json().get("co_authors", []) or []]
        assert LIAM["email"] in emails, "Primary author must see co_author emails"

    def test_co_author_detail_no_email(self, s, group_guide, liam_headers):
        # Liam is a co-author but NOT primary; emails should be stripped for him
        r = s.get(f"{API}/guides/{group_guide['id']}", headers=liam_headers, timeout=15)
        assert r.status_code == 200
        for c in r.json().get("co_authors", []) or []:
            assert "email" not in c, "SEC-004: non-primary (even co-author) should not see emails"


# =============================================================
# Brute-force guard on login + rate limit on forgot-password
# =============================================================
class TestBruteForce:
    def test_login_lockout_after_10_wrong(self, s):
        fake_email = f"TEST_bf_{uuid.uuid4().hex[:8]}@example.com"
        statuses = []
        for i in range(11):
            r = s.post(f"{API}/auth/login", json={"email": fake_email, "password": "WrongPass!"}, timeout=10)
            statuses.append(r.status_code)
        # First 10 must be 401; 11th must be 429
        assert statuses[:10] == [401] * 10, f"Expected 10x401, got {statuses[:10]}"
        assert statuses[10] == 429, f"Expected 11th to be 429, got {statuses[10]}"

    def test_maya_login_still_succeeds(self, s):
        # Successful logins don't count toward brute-force bucket; also different (email) bucket.
        r = s.post(f"{API}/auth/login", json=MAYA, timeout=10)
        assert r.status_code == 200, r.text

    def test_forgot_password_rate_limit(self, s):
        # core.py: rate_limit(8, 60) on /forgot-password: 9th call -> 429
        statuses = []
        fake = f"TEST_bf_fp_{uuid.uuid4().hex[:8]}@example.com"
        for i in range(9):
            r = s.post(f"{API}/auth/forgot-password", json={"email": fake}, timeout=10)
            statuses.append(r.status_code)
        assert statuses[:8] == [200] * 8, f"Expected first 8 to be 200, got {statuses[:8]}"
        assert statuses[8] == 429, f"Expected 9th to be 429, got {statuses[8]}"


# =============================================================
# CORS allowlist
# =============================================================
class TestCORS:
    def test_evil_origin_blocked(self, s):
        r = s.options(f"{API}/listings", headers={
            "Origin": "https://evil.com",
            "Access-Control-Request-Method": "GET",
        }, timeout=10)
        acao = r.headers.get("Access-Control-Allow-Origin")
        assert acao is None or acao == "", \
            f"CORS regression: evil.com got ACAO={acao!r}"

    def test_preview_origin_allowed(self, s):
        r = s.options(f"{API}/listings", headers={
            "Origin": BASE_URL,
            "Access-Control-Request-Method": "GET",
        }, timeout=10)
        acao = r.headers.get("Access-Control-Allow-Origin")
        assert acao == BASE_URL, f"CORS: expected {BASE_URL} allowed, got ACAO={acao!r}"
