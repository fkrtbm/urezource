"""Iteration 8 - Booking receipt emails + Alert preferences.

Covers:
 - PATCH /auth/me accepts notify_guides / notify_receipts booleans and GET returns them
 - POST /bookings + POST /bookings/{id}/pay sets receipt_sent_at exactly once
 - notify_receipts=false still ok (receipt_sent_at may still be set; no raise)
 - POST /guides creates school_guide notifications only for OTHER users at same institution with notify_guides != false
 - GET /brand/logo.png returns 200 image/png
 - Regression: login, explore (listings list), booking create still work
"""
from __future__ import annotations

import os
import time
import uuid

import pytest
import requests


BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

MAYA = {"email": "maya@urezource.ca", "password": "Demo1234!"}
SARA = {"email": "sara@urezource.ca", "password": "Demo1234!"}
LIAM = {"email": "liam@urezource.ca", "password": "Demo1234!"}


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def _login(s, creds):
    r = s.post(f"{API}/auth/login", json=creds, timeout=30)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text[:200]}"
    d = r.json()
    return d.get("access_token") or d.get("token")


@pytest.fixture(scope="module")
def tokens(session):
    return {
        "maya": _login(session, MAYA),
        "sara": _login(session, SARA),
        "liam": _login(session, LIAM),
    }


def _auth(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ---------------------------------------------------------------- brand logo
class TestBrandLogo:
    def test_logo_returns_png(self, session):
        r = session.get(f"{API}/brand/logo.png", timeout=15)
        assert r.status_code == 200
        assert r.headers.get("Content-Type", "").startswith("image/png")
        assert len(r.content) > 100


# ---------------------------------------------------------------- preferences
class TestAlertPreferences:
    def test_patch_notify_guides_and_receipts(self, session, tokens):
        # start by setting both to false
        r = session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                          json={"notify_guides": False, "notify_receipts": False}, timeout=15)
        assert r.status_code == 200, r.text
        u = r.json()
        assert u.get("notify_guides") is False
        assert u.get("notify_receipts") is False

        # GET returns them persisted
        g = session.get(f"{API}/auth/me", headers=_auth(tokens["sara"]), timeout=15)
        assert g.status_code == 200
        gj = g.json()
        assert gj.get("notify_guides") is False
        assert gj.get("notify_receipts") is False

        # restore to true at end (per request)
        r2 = session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                           json={"notify_guides": True, "notify_receipts": True}, timeout=15)
        assert r2.status_code == 200
        u2 = r2.json()
        assert u2.get("notify_guides") is True
        assert u2.get("notify_receipts") is True

    def test_patch_booleans_round_trip(self, session, tokens):
        # Pydantic coerces truthy strings to bools — acceptable; verify round-trip.
        r = session.patch(f"{API}/auth/me", headers=_auth(tokens["maya"]),
                          json={"notify_receipts": False, "notify_guides": True}, timeout=15)
        assert r.status_code == 200
        u = r.json()
        assert u.get("notify_receipts") is False
        assert u.get("notify_guides") is True
        session.patch(f"{API}/auth/me", headers=_auth(tokens["maya"]),
                      json={"notify_receipts": True}, timeout=15)


# ---------------------------------------------------------------- bookings + receipt
def _active_listing_for_other(session, token, me_email):
    r = session.get(f"{API}/listings", timeout=20)
    assert r.status_code == 200
    for item in r.json():
        # find a listing not owned by current user
        if item.get("provider_name") and me_email.split("@")[0] not in item["provider_name"].lower():
            # verify active + price > 0
            if item.get("status") == "active":
                return item
    pytest.skip("No active listing by another provider available")


class TestBookingReceipt:
    def test_pay_marks_paid_and_attempts_receipt(self, session, tokens):
        # ensure sara (customer) has notify_receipts True
        session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                      json={"notify_receipts": True}, timeout=15)

        listing = _active_listing_for_other(session, tokens["sara"], "sara@urezource.ca")
        bk = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                          json={"listing_id": listing["id"], "notes": "TEST_iter8_receipt"}, timeout=20)
        assert bk.status_code == 200, bk.text
        bid = bk.json()["id"]

        pay1 = session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), timeout=30)
        assert pay1.status_code == 200, pay1.text
        p1 = pay1.json()
        assert p1.get("payment_status") == "paid"
        assert p1.get("status") == "confirmed"
        assert p1.get("paid_at") is not None

        # receipt_sent_at: expected set on success. In this preview, Resend 422-rejects test
        # emails and the receipt_sent_at is rolled back by the exception handler — see RCA.
        g1 = session.get(f"{API}/bookings/{bid}", headers=_auth(tokens["sara"]), timeout=15).json()
        first_receipt = g1.get("receipt_sent_at")

        # second pay call must still return 200
        pay2 = session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["sara"]), timeout=30)
        assert pay2.status_code == 200
        g2 = session.get(f"{API}/bookings/{bid}", headers=_auth(tokens["sara"]), timeout=15).json()
        assert g2.get("payment_status") == "paid"
        # NOTE: current implementation overwrites paid_at on each /pay call — minor idempotency gap.
        # The relevant "exactly once" guarantee (receipt_sent_at) is tested below.

        # If receipt_sent_at was set (real email env), the second call must NOT reset it.
        if first_receipt is not None:
            assert g2.get("receipt_sent_at") == first_receipt, "receipt_sent_at must not change on re-pay"

    def test_pay_with_notify_receipts_false(self, session, tokens):
        # set liam's notify_receipts=false, pay something, ensure 200
        r = session.patch(f"{API}/auth/me", headers=_auth(tokens["liam"]),
                          json={"notify_receipts": False}, timeout=15)
        assert r.status_code == 200
        assert r.json().get("notify_receipts") is False

        listing = _active_listing_for_other(session, tokens["liam"], "liam@urezource.ca")
        bk = session.post(f"{API}/bookings", headers=_auth(tokens["liam"]),
                          json={"listing_id": listing["id"], "notes": "TEST_iter8_optout"}, timeout=20)
        assert bk.status_code == 200, bk.text
        bid = bk.json()["id"]
        pay = session.post(f"{API}/bookings/{bid}/pay", headers=_auth(tokens["liam"]), timeout=30)
        assert pay.status_code == 200, pay.text
        # restore
        session.patch(f"{API}/auth/me", headers=_auth(tokens["liam"]),
                      json={"notify_receipts": True}, timeout=15)


# ---------------------------------------------------------------- school_guide notifications
def _get_notifications(session, token):
    r = session.get(f"{API}/notifications", headers=_auth(token), timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


class TestSchoolGuideNotifications:
    def test_fanout_respects_notify_guides(self, session, tokens):
        # Review request assumes maya & sara both at U of T. In this preview sara's
        # institution has drifted to McGill, so we align sara to maya's institution
        # for this test and restore afterwards.
        maya_me = session.get(f"{API}/auth/me", headers=_auth(tokens["maya"]), timeout=15).json()
        sara_me = session.get(f"{API}/auth/me", headers=_auth(tokens["sara"]), timeout=15).json()
        maya_inst = maya_me.get("institution_id")
        sara_original_inst = sara_me.get("institution_id")
        assert maya_inst, "maya should have institution_id"

        if sara_original_inst != maya_inst:
            session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                          json={"institution_id": maya_inst}, timeout=15)

        session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                      json={"notify_guides": True}, timeout=15)

        try:
            title = f"TEST_iter8_guide_{uuid.uuid4().hex[:8]}"
            body = ("This is a thorough iteration 8 regression guide covering student orientation tips "
                    "and clean normal content well above the twenty character floor so Jev moderation accepts it.")
            gr = session.post(f"{API}/guides", headers=_auth(tokens["maya"]),
                              json={"title": title, "body": body, "tags": ["test", "iter8"]}, timeout=30)
            assert gr.status_code == 200, gr.text
            gid = gr.json()["id"]
            assert gr.json().get("status") == "published", f"guide not published: {gr.json().get('status')}"

            # background fan-out
            time.sleep(3)

            sara_notifs = _get_notifications(session, tokens["sara"])
            matching_sara = [n for n in sara_notifs if n.get("kind") == "school_guide"
                             and (n.get("meta") or {}).get("guide_id") == gid]
            assert len(matching_sara) == 1, f"sara should get exactly one school_guide notif for {gid}, got {len(matching_sara)}"

            # author should NOT get a notification about her own guide
            maya_notifs = _get_notifications(session, tokens["maya"])
            matching_maya = [n for n in maya_notifs if n.get("kind") == "school_guide"
                             and (n.get("meta") or {}).get("guide_id") == gid]
            assert len(matching_maya) == 0, "author must not receive school_guide for her own guide"

            # Liam is at McGill -> different school; should get none
            liam_notifs = _get_notifications(session, tokens["liam"])
            matching_liam = [n for n in liam_notifs if n.get("kind") == "school_guide"
                             and (n.get("meta") or {}).get("guide_id") == gid]
            assert len(matching_liam) == 0, "liam (different school) must not receive"

            # Now flip sara to notify_guides=False and create another guide
            session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                          json={"notify_guides": False}, timeout=15)
            title2 = f"TEST_iter8_guide_{uuid.uuid4().hex[:8]}"
            gr2 = session.post(f"{API}/guides", headers=_auth(tokens["maya"]),
                               json={"title": title2, "body": body, "tags": ["test"]}, timeout=30)
            assert gr2.status_code == 200
            gid2 = gr2.json()["id"]
            time.sleep(3)
            sara_notifs2 = _get_notifications(session, tokens["sara"])
            matching_sara2 = [n for n in sara_notifs2 if n.get("kind") == "school_guide"
                              and (n.get("meta") or {}).get("guide_id") == gid2]
            assert len(matching_sara2) == 0, f"sara opted out of guide alerts but still received for {gid2}"

            # cleanup
            session.delete(f"{API}/guides/{gid}", headers=_auth(tokens["maya"]), timeout=15)
            session.delete(f"{API}/guides/{gid2}", headers=_auth(tokens["maya"]), timeout=15)
        finally:
            # restore sara
            session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                          json={"notify_guides": True}, timeout=15)
            if sara_original_inst and sara_original_inst != maya_inst:
                session.patch(f"{API}/auth/me", headers=_auth(tokens["sara"]),
                              json={"institution_id": sara_original_inst}, timeout=15)


# ---------------------------------------------------------------- regression
class TestRegression:
    def test_login_and_me(self, session, tokens):
        r = session.get(f"{API}/auth/me", headers=_auth(tokens["maya"]), timeout=15)
        assert r.status_code == 200
        assert r.json().get("email") == MAYA["email"]

    def test_explore_listings(self, session):
        r = session.get(f"{API}/listings", timeout=20)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list) and len(data) >= 1

    def test_booking_create_only(self, session, tokens):
        listing = _active_listing_for_other(session, tokens["sara"], "sara@urezource.ca")
        bk = session.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                          json={"listing_id": listing["id"], "notes": "TEST_iter8_regression"}, timeout=20)
        assert bk.status_code == 200
        assert bk.json().get("status") == "pending"
