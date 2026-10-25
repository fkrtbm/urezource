"""Messaging (conversations + messages) with Jev scam guard."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from core import as_utc, db, now, make_id, strip_id, get_current_user
from models import MessageIn
from moderation import screen_message
from services import create_notification
from trust import is_blocked_between, offapp_signals, is_offensive

router = APIRouter(tags=["messages"])


def _conv_key(a: str, b: str, listing_id: Optional[str]) -> str:
    lo, hi = sorted([a, b])
    return f"{lo}:{hi}:{listing_id or 'none'}"


@router.post("/messages")
async def send_message(body: MessageIn, user: dict = Depends(get_current_user)):
    if body.to_user_id == user["id"]:
        raise HTTPException(400, "You can't message yourself")
    other = await db.users.find_one({"id": body.to_user_id, "status": {"$ne": "deleted"}})
    if not other:
        raise HTTPException(404, "Recipient not found")
    if await is_blocked_between(user["id"], body.to_user_id):
        raise HTTPException(403, "You can't message this user")
    key = _conv_key(user["id"], body.to_user_id, body.listing_id)
    conv = await db.conversations.find_one({"key": key})
    text = body.text.strip()
    if not conv:
        conv = {
            "id": make_id(), "key": key, "participants": [user["id"], body.to_user_id],
            "participant_names": {user["id"]: user["display_name"], body.to_user_id: other["display_name"]},
            "listing_id": body.listing_id, "booking_id": body.booking_id,
            "last_message": text, "last_at": now(), "created_at": now(),
        }
        await db.conversations.insert_one(conv)
    else:
        await db.conversations.update_one({"id": conv["id"]}, {"$set": {"last_message": text, "last_at": now()}})

    msg = {
        "id": make_id(), "conversation_id": conv["id"],
        "from_user_id": user["id"], "from_user_name": user["display_name"],
        "to_user_id": body.to_user_id, "text": text, "created_at": now(), "read": False,
    }
    msg.update(await screen_message(text, msg["id"], user["id"]))
    if is_offensive(text):
        msg["offensive_flag"] = True
    signals = offapp_signals(text)
    if signals:
        msg["offapp_warning"] = True
        msg["offapp_signals"] = signals
    await _record_reply_time(conv["id"], user["id"], body.to_user_id)
    await db.messages.insert_one(msg)
    await create_notification(
        user_id=body.to_user_id, kind="message", title=f"New message from {user['display_name']}",
        body=text[:100], link=f"/(app)/conversation/{conv['id']}", meta={"conversation_id": conv["id"]},
    )
    return strip_id(msg)


async def _record_reply_time(conv_id: str, sender_id: str, other_id: str) -> None:
    """If the sender is answering the other person's latest message, log how long that took (median of last 30)."""
    last = await db.messages.find_one({"conversation_id": conv_id}, {"_id": 0, "from_user_id": 1, "created_at": 1}, sort=[("created_at", -1)])
    if not last or last["from_user_id"] != other_id:
        return
    minutes = max(0.0, (now() - as_utc(last["created_at"])).total_seconds() / 60)
    u = await db.users.find_one_and_update(
        {"id": sender_id}, {"$push": {"reply_samples": {"$each": [round(minutes, 1)], "$slice": -30}}},
        projection={"reply_samples": 1}, return_document=True)
    samples = sorted((u or {}).get("reply_samples") or [])
    if samples:
        await db.users.update_one({"id": sender_id}, {"$set": {"reply_minutes": samples[len(samples) // 2], "reply_count": len(samples)}})


@router.get("/conversations")
async def list_conversations(user: dict = Depends(get_current_user)):
    convs = await db.conversations.find({"participants": user["id"]}, {"_id": 0}).sort("last_at", -1).to_list(200)
    # unread counts per conversation
    pipeline = [{"$match": {"to_user_id": user["id"], "read": False}}, {"$group": {"_id": "$conversation_id", "n": {"$sum": 1}}}]
    unread = {r["_id"]: r["n"] for r in await db.messages.aggregate(pipeline).to_list(500)}
    for c in convs:
        c["unread"] = unread.get(c["id"], 0)
    return convs


@router.get("/conversations/{conv_id}/messages")
async def conv_messages(conv_id: str, user: dict = Depends(get_current_user)):
    conv = await db.conversations.find_one({"id": conv_id})
    if not conv or user["id"] not in conv["participants"]:
        raise HTTPException(404)
    msgs = await db.messages.find({"conversation_id": conv_id}, {"_id": 0}).sort("created_at", 1).to_list(1000)
    await db.messages.update_many({"conversation_id": conv_id, "to_user_id": user["id"]}, {"$set": {"read": True}})
    return msgs
