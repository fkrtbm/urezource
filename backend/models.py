"""Pydantic request models."""
from __future__ import annotations

from typing import Optional, List, Literal

from pydantic import BaseModel, EmailStr, Field

Role = Literal["rezourcing", "rezourcer", "rezourceful"]


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    role_mode: Role = "rezourcer"
    phone: Optional[str] = Field(default=None, max_length=30)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=6, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


class DeleteAccountIn(BaseModel):
    password: Optional[str] = None


class GoogleSessionIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=512)


class AppleSignInIn(BaseModel):
    identity_token: str
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    role_mode: Role = "rezourcer"


class ProfileUpdateIn(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    role_mode: Optional[Role] = None
    institution_id: Optional[str] = None
    bio: Optional[str] = Field(default=None, max_length=300)
    offer: Optional[str] = Field(default=None, max_length=600)
    skills: Optional[List[str]] = Field(default=None, max_length=5)
    website: Optional[str] = Field(default=None, max_length=200)
    notify_favorites: Optional[bool] = None
    avatar_url: Optional[str] = None
    theme: Optional[Literal["light", "dark", "system"]] = None
    notify_bookings: Optional[bool] = None
    notify_messages: Optional[bool] = None
    notify_marketing: Optional[bool] = None
    notify_guides: Optional[bool] = None
    notify_receipts: Optional[bool] = None
    order_status: Optional[Literal["open", "closed", "off"]] = None   # open/closed sign on the profile; "off" hides it


class WeeklyAvailability(BaseModel):
    days: List[int] = Field(default_factory=list, max_length=7)   # 0=Mon … 6=Sun
    start: str = Field(default="09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(default="17:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    slot_minutes: int = Field(default=60, ge=15, le=480)


class PackageIn(BaseModel):
    tier: Literal["basic", "standard", "premium"]
    name: str = Field(min_length=1, max_length=40)
    price_cents: int = Field(ge=0, le=1_000_000)
    description: str = Field(default="", max_length=300)


class ListingIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=4000)
    category_slug: str
    listing_type: Literal["service", "rental", "guide"]
    price_cents: int = Field(ge=0)
    currency: str = "cad"
    photos: List[str] = []
    location: Optional[str] = None
    availability: Optional[str] = None
    cancellation_policy: Optional[str] = "flexible"
    weekly_availability: Optional[WeeklyAvailability] = None
    packages: List[PackageIn] = Field(default_factory=list, max_length=3)
    questions: List[str] = Field(default_factory=list, max_length=5)


class ListingUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, min_length=1, max_length=4000)
    category_slug: Optional[str] = None
    listing_type: Optional[Literal["service", "rental", "guide"]] = None
    price_cents: Optional[int] = Field(default=None, ge=0)
    photos: Optional[List[str]] = None
    location: Optional[str] = None
    availability: Optional[str] = None
    cancellation_policy: Optional[str] = None
    status: Optional[Literal["active", "paused"]] = None
    weekly_availability: Optional[WeeklyAvailability] = None
    packages: Optional[List[PackageIn]] = Field(default=None, max_length=3)
    questions: Optional[List[str]] = Field(default=None, max_length=5)


class BookingIn(BaseModel):
    listing_id: str
    scheduled_at: Optional[str] = Field(default=None, max_length=40)
    start_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    notes: Optional[str] = Field(default=None, max_length=1000)
    offer_id: Optional[str] = Field(default=None, max_length=80)
    package_tier: Optional[Literal["basic", "standard", "premium"]] = None
    answers: List[str] = Field(default_factory=list, max_length=5)


class PayIn(BaseModel):
    tip_cents: int = 0
    promo_code: Optional[str] = None


class TipIn(BaseModel):
    tip_cents: int
    mode: Literal["sheet", "checkout"] = "checkout"


class ProgressIn(BaseModel):
    step: Literal["on_my_way", "started", "picked_up"]


class DisputeIn(BaseModel):
    reason: str = Field(max_length=40)
    note: Optional[str] = Field(default=None, max_length=2000)
    photos: List[str] = []


class DisputeResolveIn(BaseModel):
    action: Literal["release", "refund_full", "refund_partial"]
    refund_cents: Optional[int] = Field(default=None, ge=1)
    note: Optional[str] = Field(default=None, max_length=1000)


class BlockIn(BaseModel):
    user_id: str


class ReportActionIn(BaseModel):
    action: Literal["dismiss", "remove_content", "suspend_user"]


class MeetupSpotIn(BaseModel):
    institution_id: str
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=200)


class MessageIn(BaseModel):
    conversation_id: Optional[str] = None
    to_user_id: str
    listing_id: Optional[str] = None
    booking_id: Optional[str] = None
    text: str = Field(min_length=1, max_length=4000)


class ReviewIn(BaseModel):
    booking_id: str
    rating: int = Field(ge=1, le=5)
    comment: str = ""


class GuideIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=20000)
    tags: List[str] = []
    cover_url: Optional[str] = None
    category_slug: Optional[str] = None
    co_author_emails: List[EmailStr] = []


class GuideInviteIn(BaseModel):
    guide_id: str
    email: EmailStr


class AIRequestIn(BaseModel):
    query: str = Field(min_length=1, max_length=1000)


class ReportIn(BaseModel):
    target_type: Literal["listing", "guide", "user", "message", "review"]
    target_id: str = Field(max_length=80)
    reason: str = Field(min_length=1, max_length=60)
    details: Optional[str] = Field(default=None, max_length=1000)


class SendCodeIn(BaseModel):
    school_email: EmailStr


class VerifyCodeIn(BaseModel):
    school_email: EmailStr
    code: str


class SupportIn(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=4000)


class RegisterPushIn(BaseModel):
    user_id: str
    platform: str
    device_token: str
