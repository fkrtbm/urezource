# uRezource — Security Fixes & Promo Code Limits

Closes the payout-link and private-file gaps found in the security audit, and gives admins proper controls over promo codes.
Students' money and private files stay with the people they belong to, and promo codes can't be overused.

## Who it's for
- **Rezourcers (sellers):** their payout setup can no longer be opened by anyone else.
- **Students in a booking or chat:** dispute photos and chat files stay private to them.
- **Admins:** can still review those files when handling disputes and reports, and get fuller control over promo codes.

## Core features and experience

### 1. Payout setup links only for the signed-in seller
- Only the seller who is logged in can start or resume their own Stripe payout setup.
- The "continue setup" and "return to app" links Stripe uses are secret, one-time and expire after a short time. They can't be guessed or built from a seller's public ID.
- If a link has expired, the seller sees a friendly page asking them to restart payout setup from their profile. No one is sent to Stripe.
- Nothing changes for sellers who have already finished payout setup.

### 2. Private dispute photos and chat files
- A dispute photo opens only for the student and the provider in that booking, and for admins.
- A chat file opens only for the two people in that conversation, and for admins.
- Anyone else, including people who aren't logged in, gets "not found", even with the exact link.
- Public images stay public: listing photos, profile pictures and guide images.
- Dispute photos and chat files uploaded before this change also become private.
- In the app, the photos look and load as they do today for the people allowed to see them.

### 3. Promo code limits (admin)
When creating or editing a code, an admin can optionally set:
- **Expiry date:** the code stops working after that date, Toronto time.
- **Total uses:** for example, the first 100 bookings only.
- **Once per student:** each student can use the code on only one booking.
- **Minimum booking amount:** for example, only works on bookings of $20 or more.

Rules:
- A use counts once the booking is paid. **Refunds and cancellations don't give the use back**, as decided.
- An open checkout holds a use. That stops a code with one use left being used on two checkouts at once. The hold is released if the checkout expires or the booking is cancelled before paying.
- Students get a clear reason when a code doesn't apply, for example: "This code has expired", "This code has reached its limit", "You've already used this code", "This code needs a booking of $20 or more".
- The admin promo list shows each code's limits, uses so far (e.g. "37 / 100"), and whether it's active, expired or used up.
- Existing codes (WELCOME15, FIVEOFF) keep working with no limits until an admin adds some.

### 4. First-booking discount can't be double-claimed
- Starting two checkouts at the same moment can no longer give a student $5 off twice. Only one checkout at a time can hold the first-booking discount.

## User flow
- **Seller:** Profile → Set up payouts → Stripe → back to the app. This works as today. Old or shared links stop working.
- **Student in a dispute:** opens the booking → sees their dispute photos as before. Someone outside the booking sees nothing.
- **Admin:** Admin → Promo codes → create a code → optionally set expiry, total uses, once per student, minimum amount → save. Later they can edit the limits or turn the code off.
- **Student at checkout:** enters a code → it either applies, or a specific reason appears. The automatic first-booking discount still applies when it's the better deal.

## UI/UX feel
- No visible change for allowed users. Security works quietly in the background.
- The admin promo form gains four optional fields, laid out compactly on a phone. Limits show as small tags on each code (e.g. "Expires Dec 31", "37/100 used", "1 per student", "Min $20").
- Error messages are short, friendly and specific. Colours follow the existing light and dark themes.

## Implementation phases
- **Phase 1 (MVP — built now):** everything above. This means locked-down payout links, private dispute and chat files with admin access, promo code limits (expiry, total uses, once per student, minimum amount, uses not given back on refund), checkout use holds, the first-booking double-claim fix and the admin promo list updates.
- **Phase 2:**
  - Promo codes limited to a specific school.
  - Scheduled start dates for codes.
  - A per-code report of the bookings, discount given and revenue impact.
- **Phase 3:**
  - Admins can see who opened private files, for dispute evidence.
  - Alerts when a seller's payout bank details change.
  - Expiring view-only links for sharing files with Stripe in chargeback disputes.

## Assumptions
- Admins can open all dispute photos and chat files (agreed).
- All four promo limits are optional and can be combined (agreed). A code with no limits behaves as it does today.
- Refunded or cancelled paid bookings still count as a use (agreed). An unpaid checkout that expires or is cancelled doesn't.
- Expiry is end of day on the chosen date, Toronto time.
- "Once per student" is checked against the student's account.
- The minimum booking amount compares against the listed price before discounts and tips.
- Existing codes get no limits by default.
- Expired payout links show a "restart from your profile" message instead of sending the seller to Stripe.
- Public images (listings, profiles, guides) stay public. Only dispute photos and chat files become private, including older ones.
- No new third-party services are needed.
