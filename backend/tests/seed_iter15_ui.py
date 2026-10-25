"""Iteration 15 UI seed: TEST promo TESTHELD15 with a real open-checkout hold (held=1). Arg 'clean' removes it."""
import asyncio, os, sys
from datetime import timedelta, datetime, timezone
import uuid
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from motor.motor_asyncio import AsyncIOMotorClient

CODE = "TESTHELD15"


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    p = await db.promo_codes.find_one({"code": CODE})
    if p:
        await db.discount_holds.delete_many({"promo_id": p["id"]})
        await db.promo_codes.delete_one({"id": p["id"]})
    if len(sys.argv) > 1 and sys.argv[1] == "clean":
        print("cleaned"); return
    pid = str(uuid.uuid4())
    n = datetime.now(timezone.utc)
    await db.promo_codes.insert_one({"id": pid, "code": CODE, "kind": "fixed", "value": 300, "active": True, "uses": 0, "held": 1,
                                     "max_uses": 5, "once_per_user": False, "created_at": n, "created_by": "test"})
    await db.discount_holds.insert_one({"id": str(uuid.uuid4()), "booking_id": f"TEST-ui15-{pid}", "user_id": "TEST-ui15", "kind": "promo",
                                        "status": "held", "promo_id": pid, "created_at": n, "expires_at": n + timedelta(hours=24)})
    print("seeded", pid)

asyncio.run(main())
