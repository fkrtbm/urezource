"""Helper: set a known signup code (123456) for a user by login email. Usage: python set_code17.py <email>"""
import asyncio
import hashlib
import os
import sys

from motor.motor_asyncio import AsyncIOMotorClient


async def main(email):
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    u = await db.users.find_one({"email": email.lower()})
    r = await db.signup_codes.update_one({"user_id": u["id"]}, {"$set": {"code_hash": hashlib.sha256(b"123456").hexdigest()}})
    print("user", u["id"], "pending_phone", u.get("pending_phone"), "phone", u.get("phone"), "updated", r.modified_count)

asyncio.run(main(sys.argv[1]))
