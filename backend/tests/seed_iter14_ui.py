"""Setup for iteration 14 UI test: TEST buyer with unpaid $25 booking (promo errors) + paid/disputed booking with a
private dispute photo; TEST promo codes with limits. Run with arg 'clean' to remove."""
import asyncio, base64, os, sys, json
import requests
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from motor.motor_asyncio import AsyncIOMotorClient

API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
EMAIL = "test_it14ui@example.com"
CALC = "270b2ac1-f527-46d6-8202-b10da829d9bf"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    u = await db.users.find_one({"email": EMAIL})
    if u:
        bids = [b["id"] async for b in db.bookings.find({"customer_id": u["id"]}, {"id": 1})]
        await db.discount_holds.delete_many({"$or": [{"user_id": u["id"]}, {"booking_id": {"$in": bids}}]})
        await db.disputes.delete_many({"booking_id": {"$in": bids}})
        await db.notifications.delete_many({"booking_id": {"$in": bids}})
        await db.bookings.delete_many({"customer_id": u["id"]})
        await db.uploads.delete_many({"owner_id": u["id"]})
        await db.users.delete_one({"id": u["id"]})
    await db.promo_codes.delete_many({"code": {"$regex": "^TEST"}})
    if len(sys.argv) > 1 and sys.argv[1] == "clean":
        print("cleaned"); return
    r = requests.post(f"{API}/auth/signup", json={"email": EMAIL, "password": "Test1234!", "display_name": "TEST UI14 Buyer"}, timeout=30)
    r.raise_for_status()
    tok, uid = r.json()["access_token"], r.json()["user"]["id"]
    h = {"Authorization": f"Bearer {tok}"}
    out = {}
    for name in ("unpaid", "disputed"):
        d = requests.get(f"{API}/listings/{CALC}/slots?days=14", timeout=30).json()
        slot = [s["at"] for day in d["days"] for s in day["slots"] if s["available"]][-1]
        b = requests.post(f"{API}/bookings", headers=h, json={"listing_id": CALC, "scheduled_at": slot}, timeout=30)
        b.raise_for_status()
        out[name] = b.json()["id"]
    await db.bookings.update_one({"id": out["unpaid"]}, {"$set": {"status": "accepted"}})
    await db.bookings.update_one({"id": out["disputed"]}, {"$set": {"payment_status": "paid", "payout_status": "held", "status": "confirmed"}})
    up = requests.post(f"{API}/uploads?purpose=dispute", headers=h, files={"file": ("p.png", PNG, "image/png")}, timeout=60).json()
    r = requests.post(f"{API}/bookings/{out['disputed']}/dispute", headers=h, json={"reason": "no_show", "note": "TEST ui dispute", "photos": [up["url"]]}, timeout=30)
    r.raise_for_status()
    out["dispute_id"] = r.json()["dispute_id"]
    out["photo_id"] = up["id"]
    now_ins = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    for code, extra in (("TESTEXP", {"expires_on": "2020-01-01"}), ("TESTMIN", {"min_amount_cents": 3000}),
                        ("TESTFULL", {"max_uses": 1, "uses": 1})):
        await db.promo_codes.insert_one({"id": f"{code}-id", "code": code, "kind": "fixed", "value": 300, "active": True, "uses": 0,
                                         "held": 0, "once_per_user": False, **extra, "created_at": now_ins, "created_by": "seed"})
    print(json.dumps({**out, "email": EMAIL, "password": "Test1234!"}))


asyncio.run(main())
