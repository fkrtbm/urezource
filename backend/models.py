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
    bio: Optional[str] = Field(default=None, max_length=500)
    avatar_url: Optional[str] = None
    theme: Optional[Literal["light", "dark", "system"]] = None
    notify_bookings: Optional[bool] = None
    notify_messages: Optional[bool] = None
    notify_marketing: Optional[bool] = None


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


class BookingIn(BaseModel):
    listing_id: str
    scheduled_at: Optional[str] = None
    notes: Optional[str] = None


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
    target_type: Literal["listing", "guide", "user", "message"]
    target_id: str
    reason: str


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
