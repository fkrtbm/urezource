"""Public legal pages (privacy policy + terms), linked from the app and from the App Store listing."""
from __future__ import annotations

import html

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["legal"])

CONTACT = "fkrtbmbusiness@gmail.com"
UPDATED = "November 2026"

PRIVACY = [
    ("Who we are", [f"uRezource is a marketplace for post-secondary students in Canada. Questions about privacy: {CONTACT}."]),
    ("What we collect", [
        "Account: first and last name, school email, phone number, school, role and profile photo.",
        "Listings, guides, messages, reviews, photos and files you upload.",
        "Bookings and payments. Card details are handled by Stripe; we never see or store card numbers.",
        "Payout details for sellers are collected by Stripe on its secure form; we only keep the payout account reference.",
        "Device and usage data needed to run the app (session logs, push notification token, crash information).",
    ]),
    ("How we use it", [
        "Verify that you are a student (school email code and SMS code).",
        "Show your listings, match you with students on your campus, and run bookings, payments, refunds and payouts.",
        "Keep the community safe: automated and human review of listings, messages and reviews, fraud and dispute handling.",
        "Send booking, message and account notifications you can turn off in Settings.",
    ]),
    ("Who we share it with", [
        "Other students: your public profile, listings and reviews.",
        "Stripe (payments and payouts), Twilio (SMS verification codes), our email and cloud hosting providers, "
        "and an AI moderation provider that checks text for safety. They only process data on our behalf.",
        "Authorities, only when the law requires it. We never sell your personal information.",
    ]),
    ("Private files", ["Dispute photos and files shared in chat are visible only to the people in that booking or conversation and to uRezource safety staff."]),
    ("Your rights (PIPEDA)", [
        "Request a copy of your data, correct it, or withdraw consent: Settings → Privacy, or email us.",
        "Delete your account at any time in Settings → Delete account. We keep records we're legally required to (e.g. payment records) for as long as the law requires.",
    ]),
    ("Storage and retention", ["Data is stored on secure servers in Canada or the United States and kept while your account is active, then up to 12 months unless the law requires longer."]),
    ("Age", ["uRezource is for post-secondary students aged 16 or older."]),
    ("Changes", ["We'll announce material changes in the app at least 30 days before they take effect."]),
]

TERMS = [
    ("Using uRezource", ["You must be a currently enrolled post-secondary student in Canada and verify your school email and phone number. One account per person."]),
    ("Listings", ["You're responsible for the accuracy, safety and legality of what you offer. Not allowed: illegal services, academic dishonesty (writing graded work, taking exams), alcohol, drugs, weapons, adult content, and asking to be paid outside uRezource."]),
    ("Fees", [
        "uRezource's fee depends on the category: 20% for study guides and notes, 18% for services and tutoring, 15% for rentals and items, 8% for uRezource Pro sellers. "
        "Buyers pay a 3% service fee at checkout and the rest is deducted from the seller's payout.",
        "Rentals include a $1.50 Trust & Protection fee paid by the buyer.",
        "uRezource Pro costs $7.99 CAD per month and renews until cancelled; cancel anytime and Pro stays active until the end of the paid month. Listing boosts cost $2.99 CAD for 7 days and are non-refundable once started.",
        "Tips go 100% to the seller. Promo codes and student discounts are paid by uRezource.",
    ]),
    ("Payments and payouts", ["Payments are processed by Stripe. Seller payouts are sent to the bank account added in the app after the booking is completed and the dispute window has passed. Refunded amounts are taken back from the seller's share."]),
    ("Disputes and safety", ["Report problems in the app. We review reports and may refund, hold payouts, remove content or suspend accounts. Meet in public places and follow campus safety guidance."]),
    ("Reviews", ["Reviews are only allowed after a completed booking and must reflect a genuine experience."]),
    ("Your content", ["You keep the rights to what you upload and give uRezource a limited licence to show it in the app."]),
    ("Liability", ["uRezource is a marketplace and isn't a party to the service or rental between students. To the extent the law allows, we aren't liable for the quality or outcome of a listing."]),
    ("Ending your account", ["You can delete your account anytime. We may suspend accounts that break these terms."]),
    ("Law", [f"These terms are governed by the laws of Ontario, Canada. Contact: {CONTACT}."]),
]


def _page(title: str, sections: list) -> HTMLResponse:
    body = "".join(f"<h2>{html.escape(h)}</h2>" + "".join(f"<p>{html.escape(p)}</p>" for p in ps) for h, ps in sections)
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · uRezource</title>
<style>body{{font-family:-apple-system,system-ui,sans-serif;max-width:720px;margin:0 auto;padding:24px;line-height:1.55;color:#111;background:#fafaf7}}
h1{{font-size:28px}}h2{{font-size:18px;margin-top:28px}}.m{{color:#666;font-size:14px}}a{{color:#3f7a3a}}
@media (prefers-color-scheme:dark){{body{{background:#000;color:#eee}}.m{{color:#aaa}}a{{color:#7BAF77}}}}</style></head>
<body><h1>uRezource {html.escape(title)}</h1><p class="m">Last updated: {UPDATED} · Contact: <a href="mailto:{CONTACT}">{CONTACT}</a></p>{body}</body></html>""")


@router.get("/legal/privacy", response_class=HTMLResponse)
async def privacy_page():
    return _page("Privacy Policy", PRIVACY)


@router.get("/legal/terms", response_class=HTMLResponse)
async def terms_page():
    return _page("Terms of Service", TERMS)


@router.get("/legal/contact")
async def contact():
    return {"email": CONTACT}
