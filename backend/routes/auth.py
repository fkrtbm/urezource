"""Auth: email/password, Google (Emergent managed), Apple, password reset, account management."""
from __future__ import annotations

import hashlib
import secrets
import os
from datetime import timedelta
from typing import Optional

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request

from trust import guard_text, clean_website
from core import (
    db, pw, logger, now, as_utc, make_id, make_token, strip_id, get_current_user, rate_limit, client_key, rl_check, rl_hit,
    PUBLIC_APP_URL,
)
from models import (
    SignupIn, LoginIn, ProfileUpdateIn, ForgotPasswordIn, ResetPasswordIn,
    ChangePasswordIn, DeleteAccountIn, GoogleSessionIn, AppleSignInIn,
)
from services import send_email, password_reset_email

router = APIRouter(prefix="/auth", tags=["auth"])

EMERGENT_AUTH_URL = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"
APPLE_JWKS_URL = "https://appleid.apple.com/auth/keys"
APPLE_ISSUER = "https://appleid.apple.com"
APPLE_AUDIENCES = [a.strip() for a in os.environ.get("APPLE_AUDIENCES", "").split(",") if a.strip()]
_apple_jwks = jwt.PyJWKClient(APPLE_JWKS_URL, cache_keys=True)

RESET_TTL_MINUTES = 30
RESET_RESEND_SECONDS = 60


def _new_user_doc(*, email: str, display_name: str, role_mode: str = "rezourcer",
                  hashed_password: Optional[str] = None, avatar_url: Optional[str] = None, **extra) -> dict:
    return {
        "id": make_id(), "email": email, "hashed_password": hashed_password,
        "display_name": display_name, "role": "user", "role_mode": role_mode,
        "institution_id": None, "institution_name": None,
        "bio": "", "avatar_url": avatar_url, "theme": "system",
        "created_at": now(), "verified_school": False,
        "notify_bookings": True, "notify_messages": True, "notify_marketing": False,
        "notify_guides": True, "notify_receipts": True,
        "auth_providers": [], **extra,
    }


def _auth_response(user: dict) -> dict:
    from routes.verify_signup import needs_verification
    u = strip_id(dict(user))
    u["needs_verification"] = needs_verification(user)
    return {"access_token": make_token(user), "user": u}


def _assert_active(user: Optional[dict]):
    if user and user.get("status") == "deleted":
        raise HTTPException(410, "This account has been deleted")


# ---------------------------------------------------------------- email/password
@router.post("/signup", dependencies=[rate_limit(30, 60)])
async def signup(body: SignupIn):
    email = body.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(409, "Email already registered")
    from routes.verify_signup import normalize_phone, assert_phone_free, school_domain_status
    school_domain_status(email)  # rejects personal mail (gmail, outlook…); unknown school domains await admin review
    extra = {}
    if body.phone:
        extra["pending_phone"] = normalize_phone(body.phone)  # saved as `phone` only once confirmed (no squatting)
        await assert_phone_free(extra["pending_phone"], None)
    doc = _new_user_doc(email=email, display_name=body.display_name.strip(), role_mode=body.role_mode,
                        hashed_password=pw.hash(body.password), auth_providers=["password"], school_email=email,
                        contact_verified=False, **extra)
    await db.users.insert_one(doc)
    return _auth_response(doc)


@router.post("/login")
async def login(body: LoginIn, request: Request):
    """Brute-force guard: 10 FAILED attempts per IP+email per 5 minutes (successful logins don't count)."""
    email = body.email.lower().strip()
    rl_key = client_key(request, email)
    rl_check(rl_key, 10, 300)
    user = await db.users.find_one({"email": email})
    _assert_active(user)
    if not user or not user.get("hashed_password") or not pw.verify(body.password, user["hashed_password"]):
        rl_hit(rl_key)
        if user and not user.get("hashed_password"):
            raise HTTPException(401, "This account uses Google or Apple sign-in. Use that, or reset your password to add one.")
        raise HTTPException(401, "Incorrect email or password")
    return _auth_response(user)


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    from routes.verify_signup import needs_verification
    return {**strip_id(dict(user)), "needs_verification": needs_verification(user)}


@router.patch("/me")
async def update_me(body: ProfileUpdateIn, user: dict = Depends(get_current_user)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    await guard_text(user["id"], "profile", updates.get("display_name"), updates.get("bio"), updates.get("offer"),
                     " ".join(updates.get("skills") or []), updates.get("website"))
    if "website" in updates:
        updates["website"] = clean_website(updates["website"])
    if "skills" in updates:
        updates["skills"] = [s.strip()[:30] for s in updates["skills"] if s.strip()][:5]
    if "display_name" in updates and updates["display_name"] != user.get("display_name"):
        last = user.get("name_changed_at")
        if last and (now() - as_utc(last)).days < 30:
            raise HTTPException(400, "You can change your display name once every 30 days")
        updates["name_changed_at"] = now()
    if "institution_id" in updates:
        inst = await db.institutions.find_one({"id": updates["institution_id"]})
        if not inst:
            raise HTTPException(404, "Institution not found")
        # Informational only — the Verified Student badge is granted solely by the school-email code flow (/verify/*).
        updates["institution_name"] = inst["name"]
    if updates:
        await db.users.update_one({"id": user["id"]}, {"$set": updates})
        # Keep denormalized names in sync
        if "display_name" in updates or "avatar_url" in updates:
            name = updates.get("display_name", user["display_name"])
            await db.listings.update_many({"provider_id": user["id"]}, {"$set": {"provider_name": name}})
            await db.guides.update_many({"author_id": user["id"]}, {"$set": {
                "author_name": name, "author_avatar_url": updates.get("avatar_url", user.get("avatar_url"))}})
    updated = await db.users.find_one({"id": user["id"]})
    return strip_id(dict(updated))


# ---------------------------------------------------------------- password reset (link)
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/forgot-password", dependencies=[rate_limit(8, 60)])
async def forgot_password(body: ForgotPasswordIn):
    """Always 200 — never reveals whether an email is registered."""
    email = body.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or user.get("status") == "deleted":
        return {"ok": True}
    recent = await db.password_resets.find_one({"user_id": user["id"], "used": False}, sort=[("created_at", -1)])
    if recent and (now() - as_utc(recent["created_at"])).total_seconds() < RESET_RESEND_SECONDS:
        return {"ok": True}
    token = secrets.token_urlsafe(32)
    reset_url = f"{PUBLIC_APP_URL}/reset-password?token={token}"
    subject, html = password_reset_email(user["display_name"], reset_url)
    try:
        await send_email(to=email, subject=subject, html=html)
    except Exception as e:
        # Never reveal whether the address exists; the failure is logged for operators.
        logger.error(f"password reset email failed for {email}: {e}")
        return {"ok": True}
    await db.password_resets.insert_one({
        "id": make_id(), "user_id": user["id"], "token_hash": _hash_token(token),
        "expires_at": now() + timedelta(minutes=RESET_TTL_MINUTES), "used": False, "created_at": now(),
    })
    return {"ok": True}


@router.post("/reset-password", dependencies=[rate_limit(20, 60)])
async def reset_password(body: ResetPasswordIn):
    rec = await db.password_resets.find_one({"token_hash": _hash_token(body.token)})
    if not rec or rec.get("used"):
        raise HTTPException(400, "This reset link is invalid or has already been used.")
    if as_utc(rec["expires_at"]) < now():
        raise HTTPException(400, "This reset link has expired. Request a new one.")
    user = await db.users.find_one({"id": rec["user_id"]})
    _assert_active(user)
    if not user:
        raise HTTPException(400, "This reset link is invalid.")
    await db.users.update_one({"id": user["id"]}, {
        "$set": {"hashed_password": pw.hash(body.new_password), "password_changed_at": now()},
        "$inc": {"token_version": 1}, "$addToSet": {"auth_providers": "password"},
    })
    await db.password_resets.update_many({"user_id": user["id"]}, {"$set": {"used": True}})
    fresh = await db.users.find_one({"id": user["id"]})
    return _auth_response(fresh)


@router.post("/change-password")
async def change_password(body: ChangePasswordIn, user: dict = Depends(get_current_user)):
    if user.get("hashed_password") and not pw.verify(body.current_password, user["hashed_password"]):
        raise HTTPException(400, "Current password is incorrect")
    if body.current_password == body.new_password:
        raise HTTPException(400, "New password must be different")
    await db.users.update_one({"id": user["id"]}, {
        "$set": {"hashed_password": pw.hash(body.new_password), "password_changed_at": now()},
        "$inc": {"token_version": 1}, "$addToSet": {"auth_providers": "password"},
    })
    fresh = await db.users.find_one({"id": user["id"]})
    return _auth_response(fresh)


@router.delete("/me")
async def delete_account(body: DeleteAccountIn, user: dict = Depends(get_current_user)):
    """Soft-delete: anonymize the account, hide listings, drop tokens & favorites."""
    if user.get("hashed_password"):
        if not body.password or not pw.verify(body.password, user["hashed_password"]):
            raise HTTPException(400, "Password is incorrect")
    uid = user["id"]
    # Email is kept (so re-login can explain the account is gone and the address can't be re-registered by a stranger);
    # everything else identifying is wiped and all tokens are revoked.
    await db.users.update_one({"id": uid}, {"$set": {
        "status": "deleted", "deleted_at": now(),
        "display_name": "Deleted user", "hashed_password": None, "avatar_url": None, "bio": "",
        "stripe_account_id": None, "auth_providers": [], "password_changed_at": now(),
    }, "$unset": {"google_sub": "", "apple_sub": ""}, "$inc": {"token_version": 1}})
    await db.listings.update_many({"provider_id": uid}, {"$set": {"status": "deleted"}})
    await db.favorites.delete_many({"user_id": uid})
    await db.guide_bookmarks.delete_many({"user_id": uid})
    await db.push_tokens.delete_many({"user_id": uid})
    await db.password_resets.delete_many({"user_id": uid})
    await db.user_sessions.delete_many({"user_id": uid})
    return {"ok": True}


# ---------------------------------------------------------------- Google (Emergent managed)
@router.post("/session", dependencies=[rate_limit(10, 60)])
async def google_session(body: GoogleSessionIn):
    """Exchange the one-time Emergent `session_id` for our own JWT (upsert user by email)."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(EMERGENT_AUTH_URL, headers={"X-Session-ID": body.session_id})
    except Exception as e:
        logger.warning(f"google session exchange error: {e}")
        raise HTTPException(401, "Google sign-in failed. Please try again.")
    if resp.status_code != 200:
        raise HTTPException(401, "Google sign-in session is invalid or expired.")
    data = resp.json()
    email = (data.get("email") or "").lower().strip()
    if not email:
        raise HTTPException(401, "Google did not return an email address.")
    user = await db.users.find_one({"email": email})
    _assert_active(user)
    if user:
        await db.users.update_one({"id": user["id"]}, {
            "$set": {"google_sub": data.get("id") or data.get("sub"), "last_login_at": now()},
            "$addToSet": {"auth_providers": "google"},
        })
        if not user.get("avatar_url") and data.get("picture"):
            await db.users.update_one({"id": user["id"]}, {"$set": {"avatar_url": data["picture"]}})
    else:
        user = _new_user_doc(email=email, display_name=(data.get("name") or email.split("@")[0]).strip(),
                             avatar_url=data.get("picture"), google_sub=data.get("id") or data.get("sub"),
                             auth_providers=["google"])
        await db.users.insert_one(user)
    if data.get("session_token"):
        await db.user_sessions.insert_one({
            "id": make_id(), "user_id": user["id"], "provider": "google",
            "session_token": data["session_token"], "created_at": now(),
            "expires_at": now() + timedelta(days=7),
        })
    fresh = await db.users.find_one({"id": user["id"]})
    return _auth_response(fresh)


# ---------------------------------------------------------------- Apple
@router.post("/apple", dependencies=[rate_limit(10, 60)])
async def apple_sign_in(body: AppleSignInIn):
    if not APPLE_AUDIENCES:
        raise HTTPException(503, "Apple sign-in is not configured")
    try:
        key = _apple_jwks.get_signing_key_from_jwt(body.identity_token).key
        claims = jwt.decode(body.identity_token, key, algorithms=["RS256"], audience=APPLE_AUDIENCES, issuer=APPLE_ISSUER)
    except jwt.PyJWTError as e:
        logger.warning(f"apple token rejected: {e}")
        raise HTTPException(401, "Apple identity token is invalid")
    apple_sub = claims["sub"]
    email = (claims.get("email") or (str(body.email).lower() if body.email else "")).strip().lower()

    user = await db.users.find_one({"apple_sub": apple_sub})
    if not user and email:
        user = await db.users.find_one({"email": email})
    _assert_active(user)
    if user:
        await db.users.update_one({"id": user["id"]}, {
            "$set": {"apple_sub": apple_sub, "last_login_at": now()},
            "$addToSet": {"auth_providers": "apple"},
        })
    else:
        if not email:
            raise HTTPException(400, "Apple did not share an email. Please allow email sharing and try again.")
        name = (body.full_name or email.split("@")[0]).strip()
        user = _new_user_doc(email=email, display_name=name, role_mode=body.role_mode,
                             apple_sub=apple_sub, auth_providers=["apple"])
        await db.users.insert_one(user)
    fresh = await db.users.find_one({"id": user["id"]})
    return _auth_response(fresh)
