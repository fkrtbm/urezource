"""uRezource fee model v2 (eBay-style): tiered platform cut taken from the provider, processing split 50/50.
Students pay exactly the listed price (+ optional tip)."""
from __future__ import annotations

TIERS = [(5000, 1500), (20000, 1200), (None, 1000)]  # (max price cents inclusive, bps)
PROC_BPS, PROC_FIXED = 290, 30                       # Stripe CA card estimate: 2.9% + 30¢
INSTANT_PAYOUT_BPS, INSTANT_MIN = 150, 60


def cut_bps(price_cents: int) -> int:
    for cap, bps in TIERS:
        if cap is None or price_cents <= cap:
            return bps
    return TIERS[-1][1]


def platform_cut(price_cents: int) -> int:
    return (int(price_cents) * cut_bps(price_cents) + 5000) // 10000


def processing_fee(total_cents: int) -> int:
    return 0 if total_cents <= 0 else (int(total_cents) * PROC_BPS + 5000) // 10000 + PROC_FIXED


def provider_processing_share(total_cents: int) -> int:
    return processing_fee(total_cents) // 2  # odd cent stays with provider


def breakdown(price_cents: int, tip_cents: int = 0, kept_cents: int | None = None) -> dict:
    """kept_cents: price actually kept after a partial refund (cut recalculated on it)."""
    kept = int(price_cents if kept_cents is None else kept_cents)
    cut = platform_cut(kept)
    proc = processing_fee(kept + tip_cents)
    prov_proc = proc // 2
    net = max(0, kept - cut - prov_proc + tip_cents)
    return {"price_cents": kept, "tip_cents": tip_cents, "cut_bps": cut_bps(kept), "platform_cut_cents": cut,
            "processing_cents": proc, "provider_processing_cents": prov_proc, "platform_processing_cents": proc - prov_proc,
            "net_cents": net, "platform_net_cents": cut - (proc - prov_proc)}


def kept_price(b: dict) -> int:
    """Listed price the provider keeps after refunds (refunds come out of the price first, then the tip)."""
    price = int(b["amount_cents"])
    return price - min(int(b.get("refunded_cents", 0) or 0), price)


def booking_breakdown(b: dict) -> dict:
    price, tip = int(b["amount_cents"]), int(b.get("tip_cents", 0))
    tip_refunded = max(0, int(b.get("refunded_cents", 0) or 0) - price)
    return breakdown(price, max(0, tip - tip_refunded), kept_price(b))


def fee_table() -> dict:
    return {"tiers": [{"up_to_cents": c, "percent": b / 100} for c, b in TIERS],
            "processing": {"percent": PROC_BPS / 100, "fixed_cents": PROC_FIXED, "split": "50/50"},
            "instant_payout": {"percent": INSTANT_PAYOUT_BPS / 100, "min_cents": INSTANT_MIN}}
