"""uRezource fee model v2 (eBay-style): tiered platform cut taken from the provider, processing split 50/50.
Students pay exactly the listed price (+ optional tip)."""
from __future__ import annotations

TIERS = [(5000, 2000), (20000, 1750), (None, 1500)]  # v3 (current): 20% / 17.5% / 15% — (max price cents inclusive, bps)
TIERS_V2 = [(5000, 1500), (20000, 1200), (None, 1000)]  # bookings created before v3 keep these rates
PROC_BPS, PROC_FIXED = 290, 30                       # Stripe CA card estimate: 2.9% + 30¢
INSTANT_PAYOUT_BPS, INSTANT_MIN = 150, 60


def cut_bps(price_cents: int, tiers=TIERS) -> int:
    for cap, bps in tiers:
        if cap is None or price_cents <= cap:
            return bps
    return tiers[-1][1]


def booking_bps(b: dict) -> int:
    """Rate locked on the booking at creation; legacy v2 bookings without one use the old tiers."""
    return int(b["cut_bps"]) if b.get("cut_bps") else cut_bps(int(b["amount_cents"]), TIERS_V2)


def platform_cut(price_cents: int, bps: int | None = None) -> int:
    return (int(price_cents) * (bps or cut_bps(price_cents)) + 5000) // 10000


def processing_fee(total_cents: int) -> int:
    return 0 if total_cents <= 0 else (int(total_cents) * PROC_BPS + 5000) // 10000 + PROC_FIXED


def provider_processing_share(total_cents: int) -> int:
    return processing_fee(total_cents) // 2  # odd cent stays with provider


def breakdown(price_cents: int, tip_cents: int = 0, kept_cents: int | None = None, discount_cents: int = 0, bps: int | None = None) -> dict:
    """kept_cents: price actually kept after a partial refund (cut recalculated on it).
    discount_cents: student discount (promo / first booking) paid out of uRezource's cut — provider net is unchanged."""
    kept = int(price_cents if kept_cents is None else kept_cents)
    cut = platform_cut(kept, bps)
    disc = min(int(discount_cents), cut) if kept > 0 else 0  # never more than the cut, even after a partial refund
    proc = processing_fee(max(0, kept - disc) + tip_cents)
    prov_proc = processing_fee(kept + tip_cents) // 2  # provider's share as if undiscounted — discounts never change provider pay
    net = max(0, kept - cut - prov_proc + tip_cents)
    return {"price_cents": kept, "tip_cents": tip_cents, "cut_bps": bps or cut_bps(kept), "platform_cut_cents": cut,
            "discount_cents": disc, "processing_cents": proc, "provider_processing_cents": prov_proc,
            "platform_processing_cents": proc - prov_proc, "net_cents": net,
            "platform_net_cents": cut - disc - (proc - prov_proc)}


def max_discount(price_cents: int, bps: int | None = None) -> int:
    """Discounts are capped at uRezource's cut so providers always get their full share."""
    return platform_cut(price_cents, bps)


def booking_breakdown(b: dict) -> dict:
    """Refunds come out of the charged price first, then the tip."""
    if b.get("fee_model") == "v4":
        return v4_booking_breakdown(b)
    price, tip = int(b["amount_cents"]), int(b.get("tip_cents", 0))
    disc = int(b.get("discount_cents", 0) or 0)
    charged_price = price - disc
    refunded = int(b.get("refunded_cents", 0) or 0)
    refunded_price = min(refunded, charged_price)
    kept = 0 if refunded_price >= charged_price else price - refunded_price
    tip_refunded = max(0, refunded - charged_price)
    return breakdown(price, max(0, tip - tip_refunded), kept, disc, booking_bps(b))


def fee_table() -> dict:
    return {"categories": [{"listing_type": k, "percent": v / 100} for k, v in CATEGORY_BPS.items()],
            "pro_percent": PRO_BPS / 100, "buyer_percent": BUYER_BPS / 100, "protection_cents": PROTECTION_CENTS,
            "pro_price_cents": 799, "boost_price_cents": 299, "boost_days": 7,
            "tiers": [{"up_to_cents": c, "percent": b / 100} for c, b in TIERS],
            "processing": {"percent": PROC_BPS / 100, "fixed_cents": PROC_FIXED, "split": "50/50"},
            "instant_payout": {"percent": INSTANT_PAYOUT_BPS / 100, "min_cents": INSTANT_MIN}}


# ---------------------------------------------------------------- v4 (current): category rates, split Airbnb-style
CATEGORY_BPS = {"guide": 2000, "service": 1800, "rental": 1500}  # digital guides/notes, services/tutoring, rentals/items
PRO_BPS = 800              # uRezource Pro sellers: flat 8% everywhere
BUYER_BPS = 300            # the buyer's "service fee" part of the rate; the seller pays the rest
PROTECTION_CENTS = 150     # rentals: Trust & Protection fee, 100% to uRezource


def rate_bps(listing_type: str | None, pro: bool = False) -> int:
    return PRO_BPS if pro else CATEGORY_BPS.get(listing_type or "service", CATEGORY_BPS["service"])


def _pct(cents: int, bps: int) -> int:
    return (int(cents) * int(bps) + 5000) // 10000


def v4_fees(price_cents: int, listing_type: str | None, pro: bool = False) -> dict:
    """Fees locked on a booking when it is created."""
    rate = rate_bps(listing_type, pro)
    buyer = _pct(price_cents, min(BUYER_BPS, rate))
    total_fee = _pct(price_cents, rate)
    return {"fee_model": "v4", "cut_bps": rate, "buyer_fee_cents": buyer, "seller_fee_cents": max(0, total_fee - buyer),
            "protection_cents": PROTECTION_CENTS if listing_type == "rental" and price_cents > 0 else 0,
            "platform_fee_cents": total_fee}


def v4_quote(price_cents: int, listing_type: str | None, pro: bool = False, discount_cents: int = 0, tip_cents: int = 0) -> dict:
    """What the buyer pays, what uRezource keeps (application fee) and what the seller gets."""
    f = v4_fees(price_cents, listing_type, pro)
    disc = max(0, min(int(discount_cents), f["buyer_fee_cents"] + f["seller_fee_cents"]))  # discounts come out of uRezource's cut
    total = int(price_cents) + f["buyer_fee_cents"] + f["protection_cents"] - disc + int(tip_cents)
    app_fee = f["buyer_fee_cents"] + f["seller_fee_cents"] + f["protection_cents"] - disc
    return {**f, "price_cents": int(price_cents), "discount_cents": disc, "tip_cents": int(tip_cents), "total_cents": total,
            "application_fee_cents": app_fee, "net_cents": int(price_cents) - f["seller_fee_cents"] + int(tip_cents)}


def v4_booking_breakdown(b: dict) -> dict:
    price, tip = int(b["amount_cents"]), int(b.get("tip_cents", 0))
    buyer, seller, prot = int(b.get("buyer_fee_cents", 0)), int(b.get("seller_fee_cents", 0)), int(b.get("protection_cents", 0))
    disc = min(int(b.get("discount_cents", 0) or 0), buyer + seller)
    late = min(int(b.get("late_tip_cents", 0) or 0), tip)  # tips added after payment: separate payments, 100% to the seller, never refunded
    total = price + buyer + prot - disc + tip - late      # the booking payment itself
    refunded = min(int(b.get("refunded_cents", 0) or 0), total)
    keep = (total - refunded) / total if total else 0.0  # Stripe refunds the application fee and seller transfer proportionally
    app_fee = round((buyer + seller + prot - disc) * keep)
    net = round((price - seller + tip - late) * keep) + late
    proc = processing_fee(total - refunded) + processing_fee(late)  # destination charges: uRezource pays Stripe's processing
    return {"price_cents": price, "tip_cents": tip, "cut_bps": int(b.get("cut_bps", 0)), "platform_cut_cents": round((buyer + seller) * keep),
            "buyer_fee_cents": buyer, "seller_fee_cents": seller, "protection_cents": round(prot * keep),
            "discount_cents": disc, "total_cents": total + late, "refunded_cents": refunded, "application_fee_cents": app_fee,
            "processing_cents": proc, "provider_processing_cents": 0, "platform_processing_cents": proc,
            "net_cents": net, "platform_net_cents": app_fee - proc}


def is_split(b: dict) -> bool:
    """Bookings whose seller share is computed by booking_breakdown (v2 and v4)."""
    return b.get("fee_model") in ("v2", "v4")


def discount_cap(b: dict) -> int:
    if b.get("fee_model") == "v4":  # never discount below what uRezource pays Stripe for processing
        fee = int(b.get("buyer_fee_cents", 0)) + int(b.get("seller_fee_cents", 0))
        charged = int(b["amount_cents"]) + int(b.get("buyer_fee_cents", 0)) + int(b.get("protection_cents", 0))
        return max(0, fee + int(b.get("protection_cents", 0)) - processing_fee(charged))
    return max_discount(int(b["amount_cents"]), booking_bps(b)) if b.get("fee_model") == "v2" else 0


def is_pro(u: dict | None) -> bool:
    return bool(u) and u.get("subscription_tier") == "pro" and u.get("subscription_status") in ("active", "trialing")
