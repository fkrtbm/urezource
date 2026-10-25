"""Setup for iteration 13 UI test: TEST customer (first-booking eligible) with 2 unpaid bookings. Run with arg 'clean' to remove."""
import asyncio, os, sys, json, uuid
import requests
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from motor.motor_asyncio import AsyncIOMotorClient

API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
EMAIL = "test_it13ui@example.com"


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    u = await db.users.find_one({"email": EMAIL})
    if u:
        await db.bookings.delete_many({"customer_id": u["id"]})
        await db.users.delete_one({"id": u["id"]})
    await db.promo_codes.delete_many({"code": {"$regex": "^TEST"}})
    if len(sys.argv) > 1 and sys.argv[1] == "clean":
        print("cleaned"); return
    r = requests.post(f"{API}/auth/signup", json={"email": EMAIL, "password": "Test1234!", "display_name": "TEST UI Buyer"}, timeout=30)
    r.raise_for_status()
    tok, uid = r.json()["access_token"], r.json()["user"]["id"]
    await db.users.update_one({"id": uid}, {"$set": {"institution_id": "45b42cb5-b306-4cca-88f2-3974bfc63f8a", "institution_name": "University of Toronto"}})
    out = {}
    for name, lid in (("mcat", "f3862934-f9dd-4894-bb1f-65195a6e1d8c"), ("calc", "270b2ac1-f527-46d6-8202-b10da829d9bf")):
        d = requests.get(f"{API}/listings/{lid}/slots?days=14", timeout=30).json()
        slot = [s["at"] for day in d["days"] for s in day["slots"] if s["available"]][-3]
        b = requests.post(f"{API}/bookings", headers={"Authorization": f"Bearer {tok}"}, json={"listing_id": lid, "scheduled_at": slot}, timeout=30)
        b.raise_for_status()
        out[name] = b.json()["id"]
    print(json.dumps(out))

asyncio.run(main())
