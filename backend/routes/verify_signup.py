"""Verified sign-up: school email + phone, confirmed with a 6-digit code sent by email (Resend) or SMS (Twilio Verify).

Codes expire after 10 minutes, can be resent after 60 seconds, max 5 sends/hour and 5 wrong tries.
SMS is available only when TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_VERIFY_SERVICE are set.
"""
from __future__ import annotations

import hashlib
import os
import random
import re
from datetime import timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr
from pymongo.errors import DuplicateKeyError

from core import db, logger, now, as_utc, strip_id, get_current_user, rate_limit
from services import send_email, verification_code_email

router = APIRouter(prefix="/auth/verify", tags=["verify"])
CODE_TTL_MIN, RESEND_SEC, MAX_SENDS_HOUR, MAX_TRIES = 10, 60, 5, 5
CONSUMER_DOMAINS = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "yahoo.ca",
                    "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "msn.com", "gmx.com", "mail.com"}


def _twilio():
    sid, token, svc = (os.environ.get(k, "") for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_VERIFY_SERVICE"))
    if not (sid and token and svc) or "placeholder" in (sid + token + svc):
        return None, None
    from twilio.rest import Client
    return Client(sid, token), svc


def sms_available() -> bool:
    return _twilio()[0] is not None


def normalize_phone(raw: str) -> str:
    """Canadian/US numbers only (+1). Returns E.164."""
    d = re.sub(r"\D", "", raw or "")
    if len(d) == 10:
        d = "1" + d
    if len(d) != 11 or not d.startswith("1") or d[1] in "01":
        raise HTTPException(400, "Use a Canadian or US mobile number, e.g. (416) 555-0123")
    return "+" + d


def school_domain_status(email: str) -> str:
    """'known' (recognised Canadian school), 'unknown' (allowed, pending admin approval) — consumer mail is rejected."""
    from routes.community import KNOWN_SCHOOL_DOMAINS
    domain = email.lower().split("@")[-1]
    if domain in CONSUMER_DOMAINS:
        raise HTTPException(400, "Use your school email (e.g. name@mail.utoronto.ca)")
    if domain in KNOWN_SCHOOL_DOMAINS or any(domain.endswith("." + d) for d in KNOWN_SCHOOL_DOMAINS):
        return "known"
    return "unknown"


async def domain_known(email: str) -> bool:
    """Recognised school: on the built-in list, or a domain an admin approved from the school review queue."""
    if school_domain_status(email) == "known":
        return True
    return bool(await db.approved_school_domains.find_one({"domain": email.lower().split("@")[-1]}))


def needs_verification(user: dict) -> bool:
    return user.get("role") != "admin" and not user.get("contact_verified")


async def assert_phone_free(phone: str, user_id: Optional[str]) -> None:
    """Only confirmed numbers block others (an unverified sign-up can't squat someone's phone)."""
    if await db.users.find_one({"phone": phone, "contact_verified": True, "id": {"$ne": user_id}, "status": {"$ne": "deleted"}}):
        raise HTTPException(409, "That phone number is already used by another account")


async def assert_school_email_free(email: str, user_id: str) -> None:
    if await db.users.find_one({"school_email": email, "contact_verified": True, "id": {"$ne": user_id}, "status": {"$ne": "deleted"}}):
        raise HTTPException(409, "That school email is already used by another account")


class StartIn(BaseModel):
    school_email: EmailStr
    phone: str
    channel: Literal["email", "sms"] = "email"


class CheckIn(BaseModel):
    code: str


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


@router.get("/status")
async def verify_status(user: dict = Depends(get_current_user)):
    rec = await db.signup_codes.find_one({"user_id": user["id"]}) or {}
    last = as_utc(rec["last_sent"]) if rec.get("last_sent") else None
    wait = max(0, RESEND_SEC - int((now() - last).total_seconds())) if last else 0
    return {"needs_verification": needs_verification(user), "sms_available": sms_available(),
            "school_email": rec.get("school_email") or user.get("school_email") or (user["email"] if "@" in user.get("email", "") else ""),
            "phone": rec.get("phone") or user.get("phone") or user.get("pending_phone") or "", "channel": rec.get("channel"), "resend_in": wait,
            "code_sent": bool(rec.get("expires_at") and as_utc(rec["expires_at"]) > now())}


@router.post("/start", dependencies=[rate_limit(20, 3600)])
async def verify_start(body: StartIn, user: dict = Depends(get_current_user)):
    email = body.school_email.lower().strip()
    school_domain_status(email)
    phone = normalize_phone(body.phone)
    await assert_phone_free(phone, user["id"])
    await assert_school_email_free(email, user["id"])
    if body.channel == "sms" and not sms_available():
        raise HTTPException(503, "Text messages aren't available yet — use email instead")
    rec = await db.signup_codes.find_one({"user_id": user["id"]}) or {}
    t = now()
    if rec.get("last_sent") and (t - as_utc(rec["last_sent"])).total_seconds() < RESEND_SEC:
        raise HTTPException(429, "Please wait a minute before asking for another code")
    sends = [s for s in rec.get("sends", []) if (t - as_utc(s)).total_seconds() < 3600]
    if len(sends) >= MAX_SENDS_HOUR:
        raise HTTPException(429, "Too many codes requested. Try again in an hour.")
    fields = {"user_id": user["id"], "school_email": email, "phone": phone, "channel": body.channel, "attempts": 0,
              "last_sent": t, "sends": sends + [t], "expires_at": t + timedelta(minutes=CODE_TTL_MIN), "code_hash": None}
    if body.channel == "email":
        code = f"{random.SystemRandom().randint(0, 999999):06d}"
        subject, html = verification_code_email(user["display_name"], code)
        try:
            await send_email(to=email, subject=subject, html=html)
        except Exception as e:
            logger.error(f"signup code email failed: {e}")
            raise HTTPException(502, "Couldn't send the email. Please try again shortly.")
        fields["code_hash"] = _hash(code)
    else:
        client, svc = _twilio()
        try:
            await run_in_threadpool(lambda: client.verify.v2.services(svc).verifications.create(to=phone, channel="sms"))
        except Exception as e:
            logger.error(f"twilio send failed: {e}")
            raise HTTPException(502, "Couldn't send the text. Check the number or use email instead.")
    await db.signup_codes.update_one({"user_id": user["id"]}, {"$set": fields}, upsert=True)
    return {"ok": True, "channel": body.channel, "sent_to": email if body.channel == "email" else phone[:-4].replace(phone[2:-4], "•" * len(phone[2:-4])) + phone[-4:],
            "resend_in": RESEND_SEC}


@router.post("/check")
async def verify_check(body: CheckIn, user: dict = Depends(get_current_user)):
    rec = await db.signup_codes.find_one({"user_id": user["id"]})
    if not rec:
        raise HTTPException(400, "Ask for a code first")
    if rec.get("attempts", 0) >= MAX_TRIES:
        raise HTTPException(429, "Too many wrong tries. Ask for a new code.")
    if as_utc(rec["expires_at"]) < now():
        raise HTTPException(400, "That code has expired — ask for a new one")
    code = re.sub(r"\D", "", body.code or "")
    await db.signup_codes.update_one({"user_id": user["id"]}, {"$inc": {"attempts": 1}})
    if rec["channel"] == "email":
        ok = len(code) == 6 and rec.get("code_hash") == _hash(code)
    else:
        client, svc = _twilio()
        if not client:
            raise HTTPException(503, "Text messages aren't available — use email instead")
        try:
            chk = await run_in_threadpool(lambda: client.verify.v2.services(svc).verification_checks.create(to=rec["phone"], code=code))
            ok = chk.status == "approved"
        except Exception as e:
            logger.warning(f"twilio check failed: {e}")
            ok = False
    if not ok:
        raise HTTPException(400, "That code isn't right — check it and try again")
    await assert_phone_free(rec["phone"], user["id"])
    await assert_school_email_free(rec["school_email"], user["id"])
    # Free the number from any unverified holder (legacy sign-ups stored it before confirmation)
    await db.users.update_many({"phone": rec["phone"], "id": {"$ne": user["id"]}, "contact_verified": {"$ne": True}},
                               {"$unset": {"phone": ""}, "$set": {"pending_phone": rec["phone"]}})
    known = await domain_known(rec["school_email"])
    sets = {"contact_verified": True, "contact_verified_at": now(), "phone": rec["phone"], "school_email": rec["school_email"],
            "phone_verified": rec["channel"] == "sms" or bool(user.get("phone_verified")),
            "school_email_verified": rec["channel"] == "email" or bool(user.get("school_email_verified")),
            "school_pending_review": not known}
    if known:
        sets.update(verified_school=True, verified_school_email=rec["school_email"], verified_at=now())
        await db.listings.update_many({"provider_id": user["id"]}, {"$set": {"provider_verified": True}})
    try:
        await db.users.update_one({"id": user["id"]}, {"$set": sets, "$unset": {"pending_phone": ""}})
    except DuplicateKeyError:
        raise HTTPException(409, "That phone number is already used by another account")
    await db.signup_codes.delete_one({"user_id": user["id"]})
    u = strip_id(dict(await db.users.find_one({"id": user["id"]})))
    u["needs_verification"] = False
    return u
