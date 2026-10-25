"""Iteration 15 — retest of iteration-14 follow-up fixes:
#2 checkout StripeError releases discount hold + 502 (Stripe faked in-process),
#3 _acquire returns reasons (max_uses race vs ukey collision on once_per_user+max_uses codes),
#4 dispute photos only attach purpose='dispute' uploads owned by disputer,
#5 GET /api/admin/promo-codes exposes held."""
from __future__ import annotations

import asyncio
import os
import sys
from types import SimpleNamespace

import pytest
import requests

sys.path.insert(0, os.path.dirname(__file__))
import test_iteration14_security_promo_limits as t14  # noqa: E402

API, H, in_proc, CREATED = t14.API, t14.H, t14.in_proc, t14.CREATED
MCAT, CALC = t14.MCAT, t14.CALC


@pytest.fixture(scope="module")
def tok():
    out = {}
    for k, c in (("admin", t14.ADMIN), ("sara", t14.SARA), ("liam", t14.LIAM), ("maya", t14.MAYA)):
        r = requests.post(f"{API}/auth/login", json=c, timeout=30)
        if r.status_code != 200:
            pytest.skip(f"login failed {c['email']}")
        out[k], out[k + "_id"] = r.json()["access_token"], r.json()["user"]["id"]
    return out


@pytest.fixture(scope="module", autouse=True)
def cleanup15():
    yield

    async def go(db, bk, promos):
        ids = [p["id"] async for p in db.promo_codes.find({"code": {"$regex": "^TEST"}}, {"id": 1})]
        await db.discount_holds.delete_many({"$or": [{"booking_id": {"$in": CREATED["bookings"]}}, {"promo_id": {"$in": ids}},
                                                     {"user_id": {"$in": CREATED["users"]}}]})
        await db.promo_codes.delete_many({"code": {"$regex": "^TEST"}})
        await db.bookings.delete_many({"id": {"$in": CREATED["bookings"]}})
        await db.notifications.delete_many({"booking_id": {"$in": CREATED["bookings"]}})
        await db.disputes.delete_many({"$or": [{"id": {"$in": CREATED["disputes"]}}, {"booking_id": {"$in": CREATED["bookings"]}}]})
        await db.uploads.delete_many({"id": {"$in": CREATED["uploads"]}})
        await db.users.delete_many({"id": {"$in": CREATED["users"]}})
    in_proc(go)


def _fake_stripe(bk, fail: bool):
    """Patch stripe in this process only: provider active, Session.create raises StripeError (or returns fake)."""
    import stripe
    orig = (bk._require_stripe, bk._account_state, stripe.checkout.Session.create, stripe.checkout.Session.expire)
    bk._require_stripe = lambda: None
    bk._account_state = lambda acct: {"active": True}

    def create(**kw):
        if fail:
            raise stripe.error.APIConnectionError("boom")
        return SimpleNamespace(id="cs_test_fake_it15", url="https://checkout.stripe.test/x")
    stripe.checkout.Session.create = staticmethod(create)
    stripe.checkout.Session.expire = staticmethod(lambda sid: None)

    def restore():
        bk._require_stripe, bk._account_state = orig[0], orig[1]
        stripe.checkout.Session.create, stripe.checkout.Session.expire = staticmethod(orig[2]), staticmethod(orig[3])
    return restore


# ---------------------------------------------------------------- Fix #2 StripeError releases hold
class TestCheckoutStripeErrorReleasesHold:
    def test_promo_hold_released_and_502(self, tok):
        t, uid = t14._signup("se1")
        b = t14._book(t, MCAT)
        p = t14._promo(tok["admin"], tag="SE", max_uses=1, value=600)

        async def go(db, bk, promos):
            from fastapi import HTTPException
            from models import PayIn
            user = await db.users.find_one({"id": uid})
            restore = _fake_stripe(bk, fail=True)
            try:
                try:
                    await bk.create_stripe_checkout(b["id"], PayIn(promo_code=p["code"]), user)
                    status, detail = 200, ""
                except HTTPException as e:
                    status, detail = e.status_code, e.detail
            finally:
                restore()
            pc = await db.promo_codes.find_one({"id": p["id"]})
            n = await db.discount_holds.count_documents({"booking_id": b["id"]})
            sid = (await db.bookings.find_one({"id": b["id"]})).get("stripe_checkout_session_id")
            return status, detail, pc.get("held", 0), n, sid
        status, detail, held, n, sid = in_proc(go)
        assert status == 502 and detail.startswith("Couldn't start checkout"), (status, detail)
        assert held == 0 and n == 0, (held, n)
        assert sid is None
        # the single-use code is still usable by someone else (quote via HTTP)
        t2, _ = t14._signup("se2")
        b2 = t14._book(t2, MCAT)
        r = requests.get(f"{API}/bookings/{b2['id']}/discount?code={p['code']}", headers=H(t2), timeout=30)
        assert r.status_code == 200 and r.json()["source"] == "promo", r.text

    def test_first_booking_hold_released_on_502(self, tok):
        t, uid = t14._signup("se3")
        b = t14._book(t, MCAT)

        async def go(db, bk, promos):
            from fastapi import HTTPException
            from models import PayIn
            user = await db.users.find_one({"id": uid})
            restore = _fake_stripe(bk, fail=True)
            try:
                try:
                    await bk.create_stripe_checkout(b["id"], PayIn(), user)
                    status = 200
                except HTTPException as e:
                    status = e.status_code
            finally:
                restore()
            return status, await db.discount_holds.count_documents({"user_id": uid})
        assert in_proc(go) == (502, 0)

    def test_success_path_keeps_hold(self, tok):
        t, uid = t14._signup("se4")
        b = t14._book(t, MCAT)
        p = t14._promo(tok["admin"], tag="SK", max_uses=3, value=600)

        async def go(db, bk, promos):
            from models import PayIn
            user = await db.users.find_one({"id": uid})
            restore = _fake_stripe(bk, fail=False)
            try:
                res = await bk.create_stripe_checkout(b["id"], PayIn(promo_code=p["code"]), user)
            finally:
                restore()
            pc = await db.promo_codes.find_one({"id": p["id"]})
            bd = await db.bookings.find_one({"id": b["id"]})
            return res, pc["held"], bd.get("stripe_checkout_session_id"), bd.get("discount_cents")
        res, held, sid, disc = in_proc(go)
        assert res["session_id"] == "cs_test_fake_it15" and held == 1 and sid == "cs_test_fake_it15" and disc == 600
        # Fix #5: admin list exposes held count
        rows = requests.get(f"{API}/admin/promo-codes", headers=H(tok["admin"]), timeout=30).json()
        row = next(x for x in rows if x["id"] == p["id"])
        assert row["held"] == 1 and row["uses"] == 0 and isinstance(row["held"], int)
        assert all("held" in x and "_id" not in x for x in rows)


# ---------------------------------------------------------------- Fix #3 _acquire reasons
class TestAcquireReasons:
    def test_once_plus_max_uses_two_students_last_use(self, tok):
        (t1, u1), (t2, u2) = t14._signup("r15a"), t14._signup("r15b")
        b1, b2 = t14._book(t1, MCAT), t14._book(t2, MCAT)
        p = t14._promo(tok["admin"], tag="OM", max_uses=1, once_per_user=True, value=900)

        async def go(db, bk, promos):
            pairs = [(await db.bookings.find_one({"id": b["id"]}), await db.users.find_one({"id": u})) for b, u in ((b1, u1), (b2, u2))]
            res = await asyncio.gather(*[promos.apply_discount(b, u, p["code"]) for b, u in pairs], return_exceptions=True)
            return res, await db.promo_codes.find_one({"id": p["id"]})
        res, pc = in_proc(go)
        errs = [r for r in res if isinstance(r, Exception)]
        assert len(errs) == 1 and errs[0].detail == "This code has reached its limit", res
        assert pc["held"] == 1

    def test_acquire_direct_limit_reason(self, tok):
        """Bypass quote pre-check: _acquire itself must report the max_uses race."""
        t, uid = t14._signup("r15c")
        b = t14._book(t, MCAT)
        p = t14._promo(tok["admin"], tag="AL", max_uses=1, once_per_user=True, value=900)

        async def go(db, bk, promos):
            user = await db.users.find_one({"id": uid})
            bd = await db.bookings.find_one({"id": b["id"]})
            q = await promos.quote_discount(bd, user, p["code"])
            await db.promo_codes.update_one({"id": p["id"]}, {"$set": {"held": 1}})  # someone else grabbed the last use
            reason = await promos._acquire(bd, user, q)
            return reason, (await db.promo_codes.find_one({"id": p["id"]}))["held"], await db.discount_holds.count_documents({"booking_id": b["id"]})
        assert in_proc(go) == ("This code has reached its limit", 1, 0)

    def test_acquire_direct_ukey_collision_reason(self, tok):
        t, uid = t14._signup("r15d")
        b1, b2 = t14._book(t, MCAT), t14._book(t, MCAT)
        p = t14._promo(tok["admin"], tag="UK", max_uses=5, once_per_user=True, value=900)

        async def go(db, bk, promos):
            user = await db.users.find_one({"id": uid})
            g = lambda i: db.bookings.find_one({"id": i})  # noqa: E731
            q1 = await promos.quote_discount(await g(b1["id"]), user, p["code"])
            q2 = await promos.quote_discount(await g(b2["id"]), user, p["code"])  # both pass pre-check
            r1 = await promos._acquire(await g(b1["id"]), user, q1)
            r2 = await promos._acquire(await g(b2["id"]), user, q2)
            return r1, r2, (await db.promo_codes.find_one({"id": p["id"]}))["held"]
        assert in_proc(go) == (None, "You've already used this code", 1)

    def test_concurrent_same_user_once_plus_max(self, tok):
        t, uid = t14._signup("r15e")
        b1, b2 = t14._book(t, MCAT), t14._book(t, MCAT)
        p = t14._promo(tok["admin"], tag="SU", max_uses=5, once_per_user=True, value=900)

        async def go(db, bk, promos):
            user = await db.users.find_one({"id": uid})
            bs = [await db.bookings.find_one({"id": i}) for i in (b1["id"], b2["id"])]
            res = await asyncio.gather(*[promos.apply_discount(b, user, p["code"]) for b in bs], return_exceptions=True)
            return res, (await db.promo_codes.find_one({"id": p["id"]}))["held"]
        res, held = in_proc(go)
        errs = [r for r in res if isinstance(r, Exception)]
        assert len(errs) == 1 and errs[0].detail == "You've already used this code", res
        assert held == 1


# ---------------------------------------------------------------- Fix #4 dispute photo purpose filter
class TestDisputePurpose:
    def test_only_own_dispute_uploads_attached(self, tok):
        b = t14._book(tok["sara"], CALC)

        async def mk_paid(db, bk, promos):
            await db.bookings.update_one({"id": b["id"]}, {"$set": {"payment_status": "paid", "payout_status": "held", "status": "confirmed"}})
        in_proc(mk_paid)
        d1 = t14._upload(tok["sara"], "dispute")
        pub = t14._upload(tok["sara"])            # avatar/listing style public upload
        chat = t14._upload(tok["sara"], "chat")   # private chat upload: not a dispute photo
        ld = t14._upload(tok["liam"], "dispute")  # someone else's dispute upload
        r = requests.post(f"{API}/bookings/{b['id']}/dispute", headers=H(tok["sara"]),
                          json={"reason": "no_show", "note": "TEST it15", "photos": [d1["id"], pub["url"], chat["id"], ld["id"]]}, timeout=30)
        assert r.status_code == 200, r.text
        d = requests.get(f"{API}/bookings/{b['id']}", headers=H(tok["sara"]), timeout=30).json()
        CREATED["disputes"].append(d["dispute_id"])
        urls = d.get("dispute_photo_urls", [])
        assert len(urls) == 1 and d1["id"] in urls[0], urls
        assert requests.get(f"{API}/files/{pub['id']}", timeout=30).status_code == 200  # stays public
        # maya (provider) can see the dispute photo, but not sara's chat upload or liam's dispute upload
        assert requests.get(f"{API}/files/{d1['id']}", headers=H(tok["maya"]), timeout=30).status_code == 200
        assert requests.get(f"{API}/files/{chat['id']}", headers=H(tok["maya"]), timeout=30).status_code == 404
        assert requests.get(f"{API}/files/{ld['id']}", headers=H(tok["maya"]), timeout=30).status_code == 404
