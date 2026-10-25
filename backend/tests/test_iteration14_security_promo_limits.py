"""Iteration 14 — Security fixes & promo code limits:
Stripe connect link tokens, private uploads (dispute/chat), dispute photos privacy + migration,
promo limits (admin CRUD/status, validation messages), discount holds (in-process, Stripe faked)."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import secrets
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "admin@urezource.ca", "password": "Admin1234!"}
SARA = {"email": "sara@urezource.ca", "password": "Demo1234!"}
LIAM = {"email": "liam@urezource.ca", "password": "Demo1234!"}
MAYA = {"email": "maya@urezource.ca", "password": "Demo1234!"}
CALC = "270b2ac1-f527-46d6-8202-b10da829d9bf"   # $25 by maya
MCAT = "f3862934-f9dd-4894-bb1f-65195a6e1d8c"   # $45 by maya
SUF = uuid.uuid4().hex[:6].upper()
CREATED = {"bookings": [], "users": [], "uploads": [], "disputes": [], "tokens": []}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def H(t):
    return {"Authorization": f"Bearer {t}"}


def in_proc(coro_fn):
    async def wrap():
        import core  # noqa: F401
        from motor.motor_asyncio import AsyncIOMotorClient
        import routes.promos as promos
        import routes.bookings as bk
        import services  # noqa: F401
        new = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        for m in list(sys.modules.values()):
            if getattr(m, "db", None) is not None and type(getattr(m, "db")).__name__ == "AsyncIOMotorDatabase":
                m.db = new
        return await coro_fn(new, bk, promos)
    return asyncio.run(wrap())


def _signup(tag):
    email = f"test_it14_{tag}_{SUF.lower()}@example.com"
    r = requests.post(f"{API}/auth/signup", json={"email": email, "password": "Test1234!", "display_name": f"TEST it14 {tag}"}, timeout=30)
    assert r.status_code == 200, r.text
    CREATED["users"].append(r.json()["user"]["id"])
    return r.json()["access_token"], r.json()["user"]["id"]


@pytest.fixture(scope="module")
def tok():
    out = {}
    for k, c in (("admin", ADMIN), ("sara", SARA), ("liam", LIAM), ("maya", MAYA)):
        r = requests.post(f"{API}/auth/login", json=c, timeout=30)
        if r.status_code != 200:
            pytest.skip(f"login failed {c['email']} {r.status_code}")
        out[k] = r.json()["access_token"]
        out[k + "_id"] = r.json()["user"]["id"]
    return out


def _book(t, listing):
    d = requests.get(f"{API}/listings/{listing}/slots?days=14", timeout=30).json()
    slots = [s["at"] for day in d["days"] for s in day["slots"] if s["available"]]
    r = requests.post(f"{API}/bookings", headers=H(t), json={"listing_id": listing, "scheduled_at": slots[-1]}, timeout=30)
    assert r.status_code == 200, r.text
    CREATED["bookings"].append(r.json()["id"])
    return r.json()


def _upload(t, purpose=None):
    url = f"{API}/uploads" + (f"?purpose={purpose}" if purpose else "")
    r = requests.post(url, headers=H(t), files={"file": ("t.png", PNG, "image/png")}, timeout=60)
    assert r.status_code == 200, r.text
    CREATED["uploads"].append(r.json()["id"])
    return r.json()


def _promo(t, **kw):
    body = {"code": f"TEST{kw.pop('tag', '')}{SUF}"[:20], "kind": "fixed", "value": 300, **kw}
    r = requests.post(f"{API}/admin/promo-codes", headers=H(t), json=body, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module", autouse=True)
def cleanup():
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
        await db.connect_link_tokens.delete_many({"token_hash": {"$in": CREATED["tokens"]}})
        await db.users.delete_many({"id": {"$in": CREATED["users"]}})
    in_proc(go)


# ---------------------------------------------------------------- (1) Stripe connect links
def _insert_token(kind, uid, minutes=30, used=False):
    raw = secrets.token_urlsafe(32)
    h = hashlib.sha256(raw.encode()).hexdigest()
    CREATED["tokens"].append(h)

    async def go(db, bk, promos):
        await db.connect_link_tokens.insert_one({"token_hash": h, "user_id": uid, "kind": kind, "used": used,
                                                 "expires_at": datetime.now(timezone.utc) + timedelta(minutes=minutes),
                                                 "created_at": datetime.now(timezone.utc)})
    in_proc(go)
    return raw


class TestConnectLinks:
    @pytest.mark.parametrize("path", ["refresh?uid=abc", "refresh?t=bad", "refresh", "return?t=bad", "return", "return?uid=abc"])
    def test_bad_links_410_no_redirect(self, path):
        r = requests.get(f"{API}/stripe/connect/{path}", allow_redirects=False, timeout=30)
        assert r.status_code == 410, (path, r.status_code)
        assert "Location" not in r.headers
        assert "expired" in r.text.lower() and "profile" in r.text.lower()

    def test_refresh_with_real_user_id_410(self, tok):
        r = requests.get(f"{API}/stripe/connect/refresh?uid={tok['maya_id']}", allow_redirects=False, timeout=30)
        assert r.status_code == 410

    def test_valid_return_token_single_use(self, tok):
        raw = _insert_token("return", tok["sara_id"])
        r = requests.get(f"{API}/stripe/connect/return?t={raw}", allow_redirects=False, timeout=30)
        assert r.status_code in (302, 307), r.status_code
        assert r.headers["Location"].endswith("/(app)/(tabs)/profile?stripe=connected")
        r2 = requests.get(f"{API}/stripe/connect/return?t={raw}", allow_redirects=False, timeout=30)
        assert r2.status_code == 410

    def test_expired_and_wrong_kind_tokens_410(self, tok):
        exp = _insert_token("return", tok["sara_id"], minutes=-1)
        assert requests.get(f"{API}/stripe/connect/return?t={exp}", allow_redirects=False, timeout=30).status_code == 410
        wrong = _insert_token("refresh", tok["sara_id"])
        assert requests.get(f"{API}/stripe/connect/return?t={wrong}", allow_redirects=False, timeout=30).status_code == 410

    def test_refresh_token_user_without_account_410(self, tok):
        raw = _insert_token("refresh", tok["liam_id"])
        r = requests.get(f"{API}/stripe/connect/refresh?t={raw}", allow_redirects=False, timeout=30)
        assert r.status_code == 410

    def test_onboarding_requires_auth(self):
        r = requests.post(f"{API}/stripe/connect/onboarding", timeout=30)
        assert r.status_code in (401, 403)


# ---------------------------------------------------------------- (2) private uploads
class TestPrivateUploads:
    @pytest.mark.parametrize("purpose", ["dispute", "chat"])
    def test_private_access_matrix(self, tok, purpose):
        up = _upload(tok["sara"], purpose)
        assert "exp=" in up["url"] and "sig=" in up["url"]
        plain = f"{API}/files/{up['id']}"
        assert requests.get(plain, timeout=30).status_code == 404
        assert requests.get(plain, headers=H(tok["liam"]), timeout=30).status_code == 404
        assert requests.get(plain, headers=H(tok["sara"]), timeout=30).status_code == 200
        assert requests.get(plain, headers=H(tok["admin"]), timeout=30).status_code == 200
        assert requests.get(f"{BASE_URL}{up['url']}", timeout=30).status_code == 200
        bad = up["url"][:-4] + ("0000" if not up["url"].endswith("0000") else "1111")
        assert requests.get(f"{BASE_URL}{bad}", timeout=30).status_code == 404
        import core
        past = int(time.time()) - 10
        assert requests.get(f"{plain}?exp={past}&sig={core.file_sig(up['id'], past)}", timeout=30).status_code == 404

    def test_public_upload_anonymous_200(self, tok):
        up = _upload(tok["sara"])
        assert up["url"] == f"/api/files/{up['id']}"
        assert requests.get(f"{BASE_URL}{up['url']}", timeout=30).status_code == 200

    def test_unknown_purpose_400(self, tok):
        r = requests.post(f"{API}/uploads?purpose=secret", headers=H(tok["sara"]), files={"file": ("t.png", PNG, "image/png")}, timeout=30)
        assert r.status_code == 400


# ---------------------------------------------------------------- dispute photos
class TestDisputePhotos:
    def test_dispute_photos_private_to_parties(self, tok):
        b = _book(tok["sara"], CALC)

        async def mk_paid(db, bk, promos):
            await db.bookings.update_one({"id": b["id"]}, {"$set": {"payment_status": "paid", "payout_status": "held", "status": "confirmed"}})
        in_proc(mk_paid)
        s1, s2 = _upload(tok["sara"], "dispute"), _upload(tok["sara"], "dispute")
        sp = _upload(tok["sara"])  # sara's own PUBLIC image (e.g. avatar): must not be hidden by attaching it
        lp = _upload(tok["liam"])  # liam's public photo: must NOT be attached/privatized
        r = requests.post(f"{API}/bookings/{b['id']}/dispute", headers=H(tok["sara"]),
                          json={"reason": "no_show", "note": "TEST dispute", "photos": [s1["url"], s2["id"], f"/api/files/{lp['id']}", sp["id"]]}, timeout=30)
        assert r.status_code == 200, r.text
        d = requests.get(f"{API}/bookings/{b['id']}", headers=H(tok["sara"]), timeout=30).json()
        CREATED["disputes"].append(d["dispute_id"])
        urls = d.get("dispute_photo_urls", [])
        assert len(urls) == 2 and all("sig=" in u for u in urls)
        assert requests.get(f"{API}/files/{lp['id']}", timeout=30).status_code == 200  # liam's photo untouched
        assert requests.get(f"{API}/files/{sp['id']}", timeout=30).status_code == 200  # public upload stays public
        for fid in (s1["id"], s2["id"]):
            plain = f"{API}/files/{fid}"
            assert requests.get(plain, timeout=30).status_code == 404
            assert requests.get(plain, headers=H(tok["liam"]), timeout=30).status_code == 404
            assert requests.get(plain, headers=H(tok["maya"]), timeout=30).status_code == 200
        pv = requests.get(f"{API}/bookings/{b['id']}", headers=H(tok["maya"]), timeout=30).json()
        assert len(pv.get("dispute_photo_urls", [])) == 2
        assert requests.get(f"{API}/bookings/{b['id']}", headers=H(tok["liam"]), timeout=30).status_code in (403, 404)
        ad = requests.get(f"{API}/admin/disputes", headers=H(tok["admin"]), timeout=30).json()
        row = next(x for x in ad if x["id"] == d["dispute_id"])
        assert len(row["photo_urls"]) == 2
        assert requests.get(f"{BASE_URL}{row['photo_urls'][0]}", timeout=30).status_code == 200

    def test_startup_migration_marks_old_dispute_photos_private(self, tok):
        up = _upload(tok["sara"])
        did = f"TEST-disp-{SUF}"
        CREATED["disputes"].append(did)

        async def go(db, bk, promos):
            await db.disputes.insert_one({"id": did, "booking_id": "TEST-none", "status": "resolved", "photos": [up["id"]],
                                          "customer_id": tok["sara_id"], "provider_id": tok["maya_id"], "created_at": datetime.now(timezone.utc)})
            import seed
            seed.db = db
            await seed.ensure_indexes()
            return await db.uploads.find_one({"id": up["id"]})
        u = in_proc(go)
        assert u["private"] is True and tok["maya_id"] in u["allowed_user_ids"]
        assert requests.get(f"{API}/files/{up['id']}", timeout=30).status_code == 404


# ---------------------------------------------------------------- (3) promo admin
class TestPromoAdmin:
    def test_create_with_limits_and_list(self, tok):
        p = _promo(tok["admin"], tag="L", expires_on="2099-12-31", max_uses=100, once_per_user=True, min_amount_cents=2000)
        assert p["max_uses"] == 100 and p["once_per_user"] is True and p["min_amount_cents"] == 2000 and p["expires_on"] == "2099-12-31"
        assert p["status"] == "active" and p["uses"] == 0 and p["held"] == 0
        rows = requests.get(f"{API}/admin/promo-codes", headers=H(tok["admin"]), timeout=30).json()
        row = next(r for r in rows if r["id"] == p["id"])
        assert row["status"] == "active" and "_id" not in row
        for c in ("WELCOME15", "FIVEOFF"):
            w = next(r for r in rows if r["code"] == c)
            assert w["status"] == "active" and not w.get("max_uses") and not w.get("expires_on") and not w.get("min_amount_cents")

    def test_patch_clear_off_expired_usedup(self, tok):
        p = _promo(tok["admin"], tag="P", max_uses=5, min_amount_cents=1000)
        u = f"{API}/admin/promo-codes/{p['id']}"
        r = requests.patch(u, headers=H(tok["admin"]), json={"clear": ["max_uses", "min_amount_cents"], "expires_on": "2020-01-01"}, timeout=30).json()
        assert "max_uses" not in r and "min_amount_cents" not in r and r["status"] == "expired"
        r = requests.patch(u, headers=H(tok["admin"]), json={"clear": ["expires_on"], "max_uses": 2}, timeout=30).json()
        assert r["status"] == "active" and r["max_uses"] == 2
        r = requests.patch(u, headers=H(tok["admin"]), json={"active": False}, timeout=30).json()
        assert r["status"] == "off"
        requests.patch(u, headers=H(tok["admin"]), json={"active": True}, timeout=30)

        async def go(db, bk, promos):
            await db.promo_codes.update_one({"id": p["id"]}, {"$set": {"uses": 2}})
        in_proc(go)
        rows = requests.get(f"{API}/admin/promo-codes", headers=H(tok["admin"]), timeout=30).json()
        assert next(x for x in rows if x["id"] == p["id"])["status"] == "used_up"

    @pytest.mark.parametrize("body", [{"max_uses": 0}, {"min_amount_cents": 0}])
    def test_bad_limits_400(self, tok, body):
        r = requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json={"code": f"TESTBAD{SUF}", "kind": "fixed", "value": 100, **body}, timeout=30)
        assert r.status_code == 400

    def test_patch_unknown_404_and_empty_400(self, tok):
        assert requests.patch(f"{API}/admin/promo-codes/nope", headers=H(tok["admin"]), json={"active": False}, timeout=30).status_code == 404
        p = _promo(tok["admin"], tag="E")
        assert requests.patch(f"{API}/admin/promo-codes/{p['id']}", headers=H(tok["admin"]), json={}, timeout=30).status_code == 400

    def test_non_admin_forbidden(self, tok):
        assert requests.get(f"{API}/admin/promo-codes", headers=H(tok["sara"]), timeout=30).status_code == 403


# ---------------------------------------------------------------- promo validation via HTTP
class TestPromoValidation:
    def test_messages(self, tok):
        t, uid = _signup("val")
        b = _book(t, CALC)  # $25
        q = lambda c: requests.get(f"{API}/bookings/{b['id']}/discount?code={c}", headers=H(t), timeout=30)  # noqa: E731
        ex = _promo(tok["admin"], tag="X", expires_on="2020-01-01")
        r = q(ex["code"]); assert r.status_code == 409 and r.json()["detail"] == "This code has expired"
        mn = _promo(tok["admin"], tag="M", min_amount_cents=3000)
        r = q(mn["code"]); assert r.status_code == 409 and r.json()["detail"] == "This code needs a booking of $30.00 or more"
        mx = _promo(tok["admin"], tag="U", max_uses=1)

        async def setup(db, bk, promos):
            await db.promo_codes.update_one({"id": mx["id"]}, {"$set": {"held": 1}})
        in_proc(setup)
        r = q(mx["code"]); assert r.status_code == 409 and r.json()["detail"] == "This code has reached its limit"
        op = _promo(tok["admin"], tag="O", once_per_user=True)
        fake = f"TEST-paid-{SUF}"
        CREATED["bookings"].append(fake)

        async def paid(db, bk, promos):
            await db.bookings.insert_one({"id": fake, "customer_id": uid, "provider_id": tok["maya_id"], "promo_code_id": op["id"],
                                          "payment_status": "refunded", "amount_cents": 2500, "status": "cancelled"})
        in_proc(paid)
        r = q(op["code"]); assert r.status_code == 409 and r.json()["detail"] == "You've already used this code"
        r = q("TESTNOPE"); assert r.status_code == 404
        off = _promo(tok["admin"], tag="F")
        requests.patch(f"{API}/admin/promo-codes/{off['id']}", headers=H(tok["admin"]), json={"active": False}, timeout=30)
        r = q(off["code"]); assert r.status_code == 404
        r = q("WELCOME15"); assert r.status_code == 200, r.text


# ---------------------------------------------------------------- (3)/(4) holds in-process
class TestHolds:
    def test_max_uses_hold_release_consume(self, tok):
        t, uid = _signup("hold")
        b1, b2 = _book(t, MCAT), _book(t, MCAT)
        p = _promo(tok["admin"], tag="H", max_uses=1, value=600)

        async def go(db, bk, promos):
            user = await db.users.find_one({"id": uid})
            get = lambda i: db.bookings.find_one({"id": i})  # noqa: E731
            await db.bookings.update_one({"id": b1["id"]}, {"$set": {"customer_id": uid}})
            r1 = await promos.apply_discount(await get(b1["id"]), user, p["code"])
            assert r1["source"] == "promo"
            assert (await db.promo_codes.find_one({"id": p["id"]}))["held"] == 1
            from fastapi import HTTPException
            try:
                await promos.apply_discount(await get(b2["id"]), user, p["code"])
                raise AssertionError("second checkout should be blocked")
            except HTTPException as e:
                assert e.status_code == 409 and e.detail == "This code has reached its limit"
            # re-checkout of same booking keeps exactly one hold
            await promos.apply_discount(await get(b1["id"]), user, p["code"])
            assert (await db.promo_codes.find_one({"id": p["id"]}))["held"] == 1
            assert await db.discount_holds.count_documents({"promo_id": p["id"]}) == 1
            # cancel (unpaid) releases
            await bk._void_checkout(await get(b1["id"]))
            assert (await db.promo_codes.find_one({"id": p["id"]}))["held"] == 0
            r2 = await promos.apply_discount(await get(b2["id"]), user, p["code"])
            assert r2["source"] == "promo"
            # lazy expiry
            await db.discount_holds.update_one({"booking_id": b2["id"]}, {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}})
            await promos.quote_discount(await get(b1["id"]), user, None)
            assert (await db.promo_codes.find_one({"id": p["id"]}))["held"] == 0
            # paid -> uses+1, held-1
            await promos.apply_discount(await get(b2["id"]), user, p["code"])
            await db.bookings.update_one({"id": b2["id"]}, {"$set": {"payment_status": "paid"}})
            await promos.consume_hold(await get(b2["id"]))
            pc = await db.promo_codes.find_one({"id": p["id"]})
            assert pc["uses"] == 1 and pc["held"] == 0
            assert (await db.discount_holds.find_one({"booking_id": b2["id"]}))["status"] == "used"
            # refund doesn't give it back
            await db.bookings.update_one({"id": b2["id"]}, {"$set": {"payment_status": "refunded"}})
            pc = await db.promo_codes.find_one({"id": p["id"]})
            return pc
        pc = in_proc(go)
        assert pc["uses"] == 1
        rows = requests.get(f"{API}/admin/promo-codes", headers=H(tok["admin"]), timeout=30).json()
        assert next(x for x in rows if x["id"] == p["id"])["status"] == "used_up"

    def test_http_cancel_and_decline_release_hold(self, tok):
        t, uid = _signup("cxl")
        b1, b2 = _book(t, MCAT), _book(t, MCAT)
        p = _promo(tok["admin"], tag="C", max_uses=10, value=600)

        async def hold(db, bk, promos):
            user = await db.users.find_one({"id": uid})
            for bid in (b1["id"], b2["id"]):
                await promos.apply_discount(await db.bookings.find_one({"id": bid}), user, p["code"])
            return (await db.promo_codes.find_one({"id": p["id"]}))["held"]
        assert in_proc(hold) == 2
        assert requests.post(f"{API}/bookings/{b1['id']}/cancel", headers=H(t), timeout=30).status_code == 200
        r = requests.post(f"{API}/bookings/{b2['id']}/decline", headers=H(tok["maya"]), timeout=30)
        assert r.status_code == 200, r.text

        async def chk(db, bk, promos):
            return (await db.promo_codes.find_one({"id": p["id"]}))["held"], await db.discount_holds.count_documents({"promo_id": p["id"]})
        assert in_proc(chk) == (0, 0)

    def test_concurrent_first_booking_single_claim(self, tok):
        t, uid = _signup("first")
        b1, b2 = _book(t, MCAT), _book(t, MCAT)

        async def go(db, bk, promos):
            user = await db.users.find_one({"id": uid})
            bs = [await db.bookings.find_one({"id": i}) for i in (b1["id"], b2["id"])]
            res = await asyncio.gather(*[promos.apply_discount(b, user, None) for b in bs])
            return [r["discount_cents"] for r in res], await db.discount_holds.count_documents({"user_id": uid})
        cents, n = in_proc(go)
        assert sorted(cents) == [0, 500], cents
        assert n == 1

    def test_concurrent_once_per_user(self, tok):
        t, uid = _signup("once")
        b1, b2 = _book(t, MCAT), _book(t, MCAT)
        p = _promo(tok["admin"], tag="W", once_per_user=True, value=900)

        async def go(db, bk, promos):
            user = await db.users.find_one({"id": uid})
            bs = [await db.bookings.find_one({"id": i}) for i in (b1["id"], b2["id"])]
            return await asyncio.gather(*[promos.apply_discount(b, user, p["code"]) for b in bs], return_exceptions=True)
        res = in_proc(go)
        errs = [r for r in res if isinstance(r, Exception)]
        oks = [r for r in res if not isinstance(r, Exception)]
        assert len(oks) == 1 and oks[0]["source"] == "promo"
        assert len(errs) == 1 and getattr(errs[0], "detail", "") == "You've already used this code"


def test_welcome_fiveoff_untouched():
    async def go(db, bk, promos):
        return [await db.promo_codes.find_one({"code": c}, {"_id": 0}) for c in ("WELCOME15", "FIVEOFF")]
    for p in in_proc(go):
        assert p["active"] and not p.get("max_uses") and not p.get("expires_on") and not p.get("min_amount_cents")


class TestHoldRaces:
    def test_concurrent_last_use_two_students(self, tok):
        (t1, u1), (t2, u2) = _signup("race1"), _signup("race2")
        b1, b2 = _book(t1, MCAT), _book(t2, MCAT)
        p = _promo(tok["admin"], tag="R", max_uses=1, value=900)

        async def go(db, bk, promos):
            pairs = [(await db.bookings.find_one({"id": b["id"]}), await db.users.find_one({"id": u})) for b, u in ((b1, u1), (b2, u2))]
            res = await asyncio.gather(*[promos.apply_discount(b, u, p["code"]) for b, u in pairs], return_exceptions=True)
            return res, await db.promo_codes.find_one({"id": p["id"]})
        res, pc = in_proc(go)
        oks = [r for r in res if not isinstance(r, Exception)]
        errs = [r for r in res if isinstance(r, Exception)]
        assert len(oks) == 1 and len(errs) == 1 and errs[0].detail == "This code has reached its limit"
        assert pc["held"] == 1 and pc["uses"] == 0

    def test_expired_first_booking_hold_frees_discount(self, tok):
        t, uid = _signup("fexp")
        b1, b2 = _book(t, MCAT), _book(t, MCAT)

        async def go(db, bk, promos):
            user = await db.users.find_one({"id": uid})
            r1 = await promos.apply_discount(await db.bookings.find_one({"id": b1["id"]}), user, None)
            q_blocked = await promos.quote_discount(await db.bookings.find_one({"id": b2["id"]}), user, None)
            await db.discount_holds.update_one({"booking_id": b1["id"]}, {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=5)}})
            q_free = await promos.quote_discount(await db.bookings.find_one({"id": b2["id"]}), user, None)
            return r1["discount_cents"], q_blocked["discount_cents"], q_free["discount_cents"]
        assert in_proc(go) == (500, 0, 500)
