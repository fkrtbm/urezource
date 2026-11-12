"""Repro: legacy unverified account still holding `phone` (unique index) makes /verify/check 500 for the real owner."""
import asyncio
import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone

import requests
from motor.motor_asyncio import AsyncIOMotorClient

API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    idx = await db.users.index_information()
    print("phone indexes:", {k: v for k, v in idx.items() if "phone" in str(v.get("key"))})
    legacy = await db.users.find_one({"phone": {"$type": "string"}, "contact_verified": {"$ne": True}})
    if not legacy:
        print("no legacy unverified phone holder; skip"); return
    suf = uuid.uuid4().hex[:6]
    r = requests.post(f"{API}/auth/signup", json={"email": f"test_it17_dup_{suf}@mail.utoronto.ca", "password": "Test1234!", "display_name": "Testy Dupe"}, timeout=20)
    tok, uid = r.json()["access_token"], r.json()["user"]["id"]
    try:
        await db.signup_codes.insert_one({"user_id": uid, "school_email": f"test_it17_dup_{suf}@mail.utoronto.ca", "phone": legacy["phone"],
                                          "channel": "email", "attempts": 0, "last_sent": datetime.now(timezone.utc), "sends": [],
                                          "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
                                          "code_hash": hashlib.sha256(b"123456").hexdigest()})
        c = requests.post(f"{API}/auth/verify/check", headers={"Authorization": f"Bearer {tok}"}, json={"code": "123456"}, timeout=20)
        print("check status:", c.status_code, c.text[:200])
    finally:
        await db.signup_codes.delete_many({"user_id": uid})
        await db.users.delete_one({"id": uid})

asyncio.run(main())
