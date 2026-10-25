"""Outbound integrations: email (Emergent Resend), push (Emergent Push), object storage, LLM parsing,
plus the in-app notification helper that fans out to push."""
from __future__ import annotations

import re
import ipaddress
from html import escape
from html.parser import HTMLParser
from typing import Optional, List
from urllib.parse import urlparse

import httpx
import requests as sync_requests
from fastapi import HTTPException

from core import (
    db, logger, now, make_id,
    EMERGENT_LLM_KEY, EMERGENT_EMAIL_KEY, EMAIL_FROM_NAME, EMAIL_BASE_URL,
    EMERGENT_PUSH_KEY, PUSH_BASE_URL, STORAGE_URL, PUBLIC_APP_URL,
)

# ---------------------------------------------------------------------------
# Email guardrail gate (copied from the Emergent Resend playbook — never weaken)
# ---------------------------------------------------------------------------
_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)


def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)


def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)


class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []


def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan(); scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks the recipient for credentials: {p!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened, numeric-host or credential-bearing URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} ≠ real link host {real!r} (G3)")


async def send_email(*, to: str, subject: str, html: str) -> Optional[str]:
    _assert_safe_email(subject, html)
    if not EMERGENT_EMAIL_KEY:
        logger.warning("EMERGENT_EMAIL_KEY not set — skipping actual email send")
        return None
    payload = {"to": [to], "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{EMAIL_BASE_URL}/api/v1/email/send",
            headers={"X-Email-Key": EMERGENT_EMAIL_KEY},
            json=payload,
        )
    if resp.status_code >= 400:
        logger.error(f"email send failed: {resp.status_code} {resp.text}")
        raise HTTPException(502, "Failed to send email")
    return resp.json().get("id")


def email_shell(inner_html: str) -> str:
    """Shared branded wrapper for all transactional templates (server-side only)."""
    base = PUBLIC_APP_URL.rstrip("/")
    name = escape(EMAIL_FROM_NAME)
    # Brand rule: only the "uR" in uRezource is green
    wordmark = (f'<span style="color:#22C55E">{name[:2]}</span>{name[2:]}' if name.startswith("uR") else name)
    if base.startswith("https://"):
        brand = (f'<img src="{escape(base, quote=True)}/api/brand/logo.png" width="72" height="72" alt="{name}" '
                 f'style="display:block;margin:0 auto 8px auto;border-radius:16px;border:0">')
    else:
        brand = ""
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f2f4f2">'
        f'<tr><td style="padding:24px 12px">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="max-width:520px;margin:0 auto;background:#ffffff;border-radius:16px;overflow:hidden;'
        f'font-family:Arial,sans-serif">'
        f'<tr><td style="background:#000000;padding:24px;text-align:center">{brand}'
        f'<div style="color:#F5F3EE;font-size:20px;font-weight:800;letter-spacing:0.5px">{wordmark}</div>'
        f'</td></tr>'
        f'<tr><td style="padding:24px;color:#111111">{inner_html}'
        f'<p style="font-size:12px;color:#888;margin-top:24px">Sent by {name}. '
        f'We will never ask for your password by email.</p>'
        f'</td></tr></table>'
        f'</td></tr></table>'
    )


def verification_code_email(display_name: str, code: str) -> tuple[str, str]:
    subject = f"Your {EMAIL_FROM_NAME} verification code"
    html = email_shell(
        f'<p style="font-size:15px">Hi {escape(display_name)},</p>'
        f'<p style="font-size:15px">Here is your verification code:</p>'
        f'<div style="font-size:34px;font-weight:800;letter-spacing:6px;'
        f'padding:16px;background:#DEE8DD;border-radius:12px;text-align:center;'
        f'color:#324B30;margin:12px 0">{escape(code)}</div>'
        f'<p style="font-size:13px;color:#555">This code expires in 15 minutes. '
        f'Enter it in the app to earn your Verified Student badge.</p>'
    )
    return subject, html


def password_reset_email(display_name: str, reset_url: str) -> tuple[str, str]:
    subject = f"Reset your {EMAIL_FROM_NAME} password"
    link = escape(reset_url, quote=True)
    html = email_shell(
        f'<p style="font-size:15px">Hi {escape(display_name)},</p>'
        f'<p style="font-size:15px">We received a request to reset your password. '
        f'Tap the button below to choose a new one.</p>'
        f'<p style="margin:20px 0"><a href="{link}" style="display:inline-block;padding:14px 24px;'
        f'background:#577A55;color:#ffffff;border-radius:999px;text-decoration:none;font-weight:700">'
        f'Choose a new password</a></p>'
        f'<p style="font-size:13px;color:#555">This link expires in 30 minutes and can only be used once. '
        f'If you did not request this, you can safely ignore this email — your password will not change.</p>'
    )
    return subject, html


def _money(cents: int, currency: str) -> str:
    return f"${int(cents) / 100:,.2f} {escape((currency or 'cad').upper())}"


def booking_receipt_email(booking: dict, customer_name: str) -> tuple[str, str]:
    subject = f"Your {EMAIL_FROM_NAME} receipt — {booking['listing_title'][:60]}"
    cur = booking.get("currency", "cad")
    amount = int(booking["amount_cents"])
    fee = 0 if booking.get("fee_model") == "v2" else int(booking.get("platform_fee_cents", 0))
    disc = int(booking.get("discount_cents", 0) or 0)
    tip = int(booking.get("tip_cents", 0))
    paid = booking.get("paid_at")
    paid_str = paid.strftime("%b %d, %Y %H:%M UTC") if hasattr(paid, "strftime") else escape(str(paid or ""))
    row = ('<tr><td style="padding:8px 0;color:#555;font-size:14px">{0}</td>'
           '<td style="padding:8px 0;text-align:right;font-size:14px;color:#111">{1}</td></tr>')
    rows = "".join([
        row.format("Booking", escape(booking["listing_title"])),
        row.format("Provider", escape(booking.get("provider_name", ""))),
        row.format("Receipt #", escape(booking["id"][:8].upper())),
        row.format("Paid on", paid_str),
        row.format("Service price", _money(amount, cur)),
    ] + ([row.format("Service fee", _money(fee, cur))] if fee else [])
      + ([row.format(escape(booking.get("discount_label") or "Discount"), "−" + _money(disc, cur))] if disc else []) + ([row.format("Tip (100% to provider)", _money(tip, cur))] if tip else []))
    html = email_shell(
        f'<p style="font-size:15px">Hi {escape(customer_name)},</p>'
        f'<p style="font-size:15px">Thanks for your payment. It is protected by uRezource Payment Protection '
        f'and held until your booking is complete. '
        f'Keep this email as your proof of payment.</p>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="border-top:1px solid #e5e5e5;border-bottom:1px solid #e5e5e5;margin:16px 0">{rows}'
        f'<tr><td style="padding:12px 0;font-weight:800;font-size:16px;border-top:1px solid #e5e5e5">Total paid</td>'
        f'<td style="padding:12px 0;text-align:right;font-weight:800;font-size:16px;color:#16A34A;'
        f'border-top:1px solid #e5e5e5">{_money(amount + fee - disc + tip, cur)}</td></tr></table>'
        f'<p style="font-size:13px;color:#555">You can view this booking anytime in the Bookings tab of the app. '
        f'If the booking is cancelled, your refund will go back to the original payment method.</p>'
    )
    return subject, html


# ---------------------------------------------------------------------------
# Push (Emergent managed relay) — dormant until EMERGENT_PUSH_KEY is real
# ---------------------------------------------------------------------------
def push_enabled() -> bool:
    return bool(EMERGENT_PUSH_KEY and EMERGENT_PUSH_KEY != "placeholder")


async def send_push(recipients: List[str], data: dict) -> None:
    if not recipients or not push_enabled():
        return
    if "title" not in data or "message" not in data:
        return
    payload = {"recipients": recipients[:100], "data": data}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{PUSH_BASE_URL}/api/v1/push/trigger",
                headers={"X-Push-Key": EMERGENT_PUSH_KEY},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning(f"push send returned {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        logger.warning(f"push relay error: {e}")


async def register_push_upstream(user_id: str, platform: str, device_token: str) -> None:
    if not push_enabled():
        return
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{PUSH_BASE_URL}/api/v1/push/users/register",
                headers={"X-Push-Key": EMERGENT_PUSH_KEY},
                json={"user_id": user_id, "platform": platform, "device_token": device_token},
            )
            if resp.status_code >= 400:
                logger.warning(f"push register upstream {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        logger.warning(f"push register relay error: {e}")


# ---------------------------------------------------------------------------
# In-app notifications (respect user preferences, fan out to push)
# ---------------------------------------------------------------------------
async def create_notification(*, user_id: str, kind: str, title: str, body: str,
                              link: Optional[str] = None, meta: Optional[dict] = None) -> None:
    user = await db.users.find_one({"id": user_id})
    if not user or user.get("status") == "deleted":
        return
    if kind == "booking" and not user.get("notify_bookings", True):
        return
    if kind == "message" and not user.get("notify_messages", True):
        return
    if kind == "marketing" and not user.get("notify_marketing", False):
        return
    if kind == "school_guide" and not user.get("notify_guides", True):
        return
    await db.notifications.insert_one({
        "id": make_id(), "user_id": user_id, "kind": kind, "title": title,
        "body": body, "link": link, "meta": meta or {},
        "read": False, "created_at": now(),
    })
    try:
        await send_push([user_id], {"title": title, "message": body, "action_url": link or "/"})
    except Exception as e:
        logger.warning(f"push send failed (non-blocking): {e}")


# ---------------------------------------------------------------------------
# Object storage (Emergent managed) — sync helpers run in a threadpool
# ---------------------------------------------------------------------------
_storage_key: Optional[str] = None


def _init_storage_sync() -> Optional[str]:
    global _storage_key
    if _storage_key:
        return _storage_key
    if not EMERGENT_LLM_KEY:
        return None
    try:
        resp = sync_requests.post(f"{STORAGE_URL}/init", json={"emergent_key": EMERGENT_LLM_KEY}, timeout=30)
        resp.raise_for_status()
        _storage_key = resp.json().get("storage_key")
        return _storage_key
    except Exception as e:
        logger.warning(f"storage init failed: {e}")
        return None


def _reset_key():
    global _storage_key
    _storage_key = None


def put_object_sync(path: str, data: bytes, content_type: str) -> dict:
    key = _init_storage_sync()
    if not key:
        raise RuntimeError("Storage not initialized")
    headers = {"X-Storage-Key": key, "Content-Type": content_type}
    resp = sync_requests.put(f"{STORAGE_URL}/objects/{path}", headers=headers, data=data, timeout=120)
    if resp.status_code == 503:  # stale key: reset and retry once
        _reset_key()
        headers["X-Storage-Key"] = _init_storage_sync() or ""
        resp = sync_requests.put(f"{STORAGE_URL}/objects/{path}", headers=headers, data=data, timeout=120)
    resp.raise_for_status()
    return resp.json()


def get_object_sync(path: str) -> tuple[bytes, str]:
    key = _init_storage_sync()
    resp = sync_requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=60)
    if resp.status_code == 503:
        _reset_key()
        resp = sync_requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": _init_storage_sync()}, timeout=60)
    resp.raise_for_status()
    return resp.content, resp.headers.get("Content-Type", "application/octet-stream")


# ---------------------------------------------------------------------------
# LLM query parsing (Emergent Universal Key)
# ---------------------------------------------------------------------------
async def parse_query_with_llm(query: str) -> dict:
    fallback = {"listing_type": None, "category_slug": None, "keywords": query.split()[:5],
                "budget_cents": None, "timing": None, "location": None}
    if not EMERGENT_LLM_KEY:
        return fallback
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        import json
        system = (
            "You parse Canadian student marketplace queries into JSON. "
            "Return ONLY valid JSON with keys: listing_type (service|rental|guide|null), "
            "category_slug (one of: tutoring, grad-photos, moving, meal-prep, notes, "
            "fitness, beauty, rides, textbooks, storage, bikes, electronics, kitchen, "
            "guides, how-tos, or null), keywords (array of strings), budget_cents (int|null), "
            "timing (string|null), location (string|null)."
        )
        chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=make_id(), system_message=system).with_model("openai", "gpt-5.4-mini")
        resp = await chat.send_message(UserMessage(text=query))
        text = resp if isinstance(resp, str) else str(resp)
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            data = json.loads(m.group(0))
            fallback.update({k: data.get(k, fallback.get(k)) for k in fallback})
        return fallback
    except Exception as e:
        logger.warning(f"AI parse failed: {e}")
        return fallback
