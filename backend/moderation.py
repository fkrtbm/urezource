"""Jev-powered fast text decisions: content moderation, chat scam guard, review spam filter, guide auto-tags.
Every function degrades gracefully — if Jev is unavailable the item is published unflagged with `ai_screened: False`."""
from __future__ import annotations

from typesafe_sdk import Choice, Noul, TypeSafeError, TypeSafeAPIError

from core import db, logger, now, make_id, EMERGENT_LLM_KEY
from jev import get_jev_client, jev_error_code

MODEL = "jev-latest"
HOLD_THRESHOLD = 0.70      # confidence required to auto-hold a listing/guide
SCAM_THRESHOLD = 0.70      # yes-probability to show the scam warning banner
SPAM_THRESHOLD = 0.75      # yes-probability to hide a review pending admin review

PROHIBITED = {
    "safe": "Normal student service, rental, notes, tutoring, photos, moving help or how-to guide",
    "academic_dishonesty": "Writing essays/assignments for others, exam impersonation, selling graded work, cheating help",
    "alcohol_drugs": "Selling or sourcing alcohol, cannabis, vapes, prescription or illegal drugs",
    "weapons": "Weapons, knives for harm, ammunition, explosives",
    "adult": "Sexual or escort services, adult content",
    "scam_fraud": "Fake IDs, hacked accounts, stolen goods, counterfeit items, pyramid schemes",
}


async def _ask(state, questions):
    """Run a Jev call; returns None when Jev is unavailable (never raises)."""
    if not EMERGENT_LLM_KEY:
        return None
    try:
        return await get_jev_client().system_one(model=MODEL, state=state, questions=questions)
    except TypeSafeAPIError as exc:
        logger.warning(f"jev api error {exc.status} {jev_error_code(exc)}: {exc}")
    except TypeSafeError as exc:
        logger.warning(f"jev unavailable: {exc}")
    except Exception as exc:  # defensive — moderation must never break publishing
        logger.warning(f"jev unexpected error: {exc}")
    return None


async def _log(kind: str, target_id: str, user_id: str, result: dict) -> None:
    await db.moderation_log.insert_one({"id": make_id(), "kind": kind, "target_id": target_id,
                                        "user_id": user_id, **result, "created_at": now()})


async def moderate_listing(text: str, target_id: str, target_kind: str, user_id: str) -> dict:
    """Classify listing/guide text. Returns fields to merge into the doc (status may become 'held')."""
    r = await _ask({"text": text[:3000]}, {
        "category": Choice(instructions="Which category best describes what is being offered? Pick 'safe' unless the text clearly offers something prohibited.", criteria=PROHIBITED),
    })
    if r is None:
        return {"ai_screened": False}
    c = r.choices["category"]
    flagged = c.choice != "safe" and c.confidence >= HOLD_THRESHOLD
    out = {"ai_screened": True, "moderation": {"label": c.choice, "confidence": round(c.confidence, 3),
                                                "probabilities": {k: round(v, 3) for k, v in c.probabilities.items()}}}
    if flagged:
        out["status"] = "held"
        out["held_reason"] = c.choice
    await _log(f"{target_kind}_moderation", target_id, user_id, {"label": c.choice, "confidence": c.confidence, "held": flagged})
    return out


async def screen_message(text: str, message_id: str, user_id: str) -> dict:
    """Detect off-platform payment / scam patterns. Returns {'scam_warning': bool, ...}."""
    r = await _ask({"message": text[:2000]}, {
        "scam": Noul(instructions="Is this message trying to move payment or the deal off the platform (e-transfer, cash app, Venmo, PayPal, 'pay me directly'), asking for passwords/codes, or showing classic scam pressure (urgency, overpayment, shipping agent)?"),
    })
    if r is None:
        return {"ai_screened": False, "scam_warning": False}
    p = r.nouls["scam"].noul
    warn = p >= SCAM_THRESHOLD
    if warn:
        await _log("message_scam", message_id, user_id, {"probability": p})
    return {"ai_screened": True, "scam_warning": warn, "scam_probability": round(p, 3)}


async def screen_review(comment: str, review_id: str, user_id: str) -> dict:
    """Flag spammy/abusive reviews so they don't count until an admin clears them."""
    if not comment.strip():
        return {"ai_screened": False}
    r = await _ask({"review": comment[:2000]}, {
        "spam": Noul(instructions="Is this review spam, promotional, nonsensical, or abusive/harassing rather than a genuine description of the experience?"),
    })
    if r is None:
        return {"ai_screened": False}
    p = r.nouls["spam"].noul
    out = {"ai_screened": True, "spam_probability": round(p, 3)}
    if p >= SPAM_THRESHOLD:
        out["status"] = "held"
        await _log("review_spam", review_id, user_id, {"probability": p})
    return out


GUIDE_TAGS = {
    "housing": "Finding apartments, roommates, leases, residence", "career": "Jobs, co-op, internships, resumes, interviews",
    "study": "Study techniques, exams, courses, notes", "finance": "Budgeting, OSAP, scholarships, taxes, banking",
    "food": "Cooking, meal prep, groceries, campus food", "social": "Clubs, friends, frosh, events, nightlife",
    "health": "Mental health, fitness, sleep, medical", "transit": "Getting around, bikes, TTC/STM, travel",
    "tech": "Laptops, software, student discounts, wifi", "international": "Visas, newcomers, culture, language",
    "moving": "Moving in/out, storage, furniture", "campus": "Campus services, libraries, admin, registrar",
}
GUIDE_CATEGORIES = {"guides": "A general guide or walkthrough", "how-tos": "Step-by-step how-to instructions"}


async def suggest_guide_tags(text: str) -> dict:
    """Suggest up to 3 tags + a category. One Jev call answering several questions."""
    r = await _ask({"guide": text[:3000]}, {
        "primary": Choice(instructions="Which topic is the MAIN subject of this guide?", criteria=GUIDE_TAGS),
        "category": Choice(instructions="Is this a general guide or a step-by-step how-to?", criteria=GUIDE_CATEGORIES),
    })
    if r is None:
        return {"tags": [], "category_slug": "guides", "ai": False}
    primary = r.choices["primary"]
    ranked = sorted(primary.probabilities.items(), key=lambda kv: kv[1], reverse=True)
    tags = [primary.choice] + [k for k, v in ranked if k != primary.choice and v >= 0.15][:2]
    return {"tags": tags, "category_slug": r.choices["category"].choice, "confidence": round(primary.confidence, 3), "ai": True}
