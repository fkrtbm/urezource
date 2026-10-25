# uRezource: Marketplace Revenue, Payment Methods & Provider Profiles

uRezource takes an eBay-style cut of 10–15% of every booking, depending on price. Students pay with Apple Pay, Google Pay, cards, Klarna, Afterpay or PayPal (where Stripe offers them), and the provider receives the rest by bank deposit or instant cash-out once the service is complete.
Provider (Rezourcer) profiles become richer: a bio, a description of what they offer, a business website, and favouriting. Offensive names, bios and reviews are blocked automatically.

## Who it's for
- **Students who book (Rezourcing):** pay the way they already like, and save their favourite providers.
- **Students who provide (Rezourcer):** see exactly what they'll earn, get paid to their bank or instantly to a debit card, and present themselves professionally.
- **You, the creator:** earn a predictable cut on every completed booking, paid automatically to your own bank account.

## Core features and experience

### 1. Price-based platform cut (eBay-style)
- The cut is tiered by the booking's price:
  - 15% on bookings up to $50
  - 12% on bookings from $50.01 to $200
  - 10% on bookings over $200
- The cut is taken from the provider's payout. Students pay exactly the listed price. This replaces today's 20% fee added on top for the student.
- **Processing fees:** card and wallet processing fees (about 2.9% + 30¢; Klarna and Afterpay cost more) are split 50/50 between you and the provider.
- **Tips:** no cut is taken on tips. Only the provider's half of the processing fee on the tip amount is deducted.
- **Partial refunds:** if an admin gives a partial refund in a dispute, the cut is recalculated on the amount actually kept.
- **Provider earnings preview:** when creating or editing a listing (and each package), providers see a live line: "Students pay $40 · you'll earn about $33.20 after the 15% uRezource fee and processing."
- The fee tiers are shown on a short "How fees work" page linked from listing creation and from Earnings.

### 2. Payment methods at checkout
- The student pays through Stripe's secure checkout page, which shows the methods available for that payment:
  - Apple Pay (iPhone and Safari)
  - Google Pay (Android and Chrome)
  - Credit and debit cards
  - Klarna and Afterpay (pay in instalments; the provider is still paid in full)
  - PayPal, which only appears if Stripe enables it for your Canadian account
- You turn each method on or off in your Stripe dashboard. The app doesn't need to change.
- Payment Protection stays as it is: the money is held until the booking is complete, then released (or automatically 3 days later), and cancelling before release gives a full refund.

### 3. Getting paid: providers
- **Setting up payouts:** "Set up payouts" opens Stripe's secure form, where the provider enters their Canadian bank account (transit, institution and account number). uRezource never sees or stores the bank details.
- **Standard deposit (free):** once money is released, it reaches the provider's bank automatically in about 2–3 business days.
- **Instant cash-out (optional):** providers can add a Canadian debit card and tap "Cash out now" on the Earnings page. The money arrives in about 30 minutes, for a 1.5% fee (Stripe's minimum is $0.60).
- **Earnings page additions:**
  - Available to cash out, then Releasing, Held and Paid out
  - Each booking shows its price, the uRezource fee, the processing share, the tip and the net earned
  - Payout history, with the status of each deposit (on its way, deposited, failed)
- **Problems and reminders:**
  - Providers are notified when a payout is sent, when it's deposited, and if it fails (for example, a wrong account number), with a button to fix the details.
  - Providers with an unfinished payout setup see a reminder on their profile and on new booking requests.

### 4. Getting paid: you (the creator)
- Your cut stays in your uRezource Stripe account, and Stripe deposits it automatically to the bank account you add in the Stripe dashboard, on whatever schedule you choose there (daily, weekly or monthly).
- The admin dashboard gets a Revenue card:
  - Fees earned (today, this month, all time)
  - Processing costs, net revenue, and money currently held for providers
  - A monthly CSV export for bookkeeping

### 5. Provider profiles (Rezourcers)
- Providers can edit their profile:
  - Display name and photo
  - Bio (up to 300 characters)
  - "What I offer" (up to 600 characters, for example "Calculus and physics tutoring, first and second year")
  - Up to 5 skill or subject tags
  - Business or personal website (optional, must be a valid https link)
- The public profile shows all of the above, plus verified-student status, rating, reply-time badge, completed bookings and active listings.
- **Website safety:** links open in the browser with a "You're leaving uRezource" notice. Links are checked against known scam and adult domains, and blocked ones aren't saved.

### 6. Favourite Rezourcers
- A heart button on provider profiles and on listing cards lets students favourite a provider.
- **My favourites:** a list on the Profile tab with each favourite's latest listings.
- Students get an in-app notification and push alert when a favourited provider posts a new listing. This can be turned off with a "Favourites" toggle in Settings.
- Providers see how many students have favourited them; they can't see who.

### 7. Offensive content is prohibited
- What's checked when it's saved:
  - Usernames and display names
  - Bios, "What I offer" and website links
  - Reviews and review replies
  - Listing and guide titles and text
  - Report and dispute notes
- Each check uses a fast word filter for slurs and hate speech, plus an AI check (the existing AI moderation) for harassment, sexual content and threats.
- **What happens:**
  - Clearly offensive content is rejected straight away, with a friendly message ("Please remove offensive language to save").
  - Borderline content is saved but held for admin review, and stays hidden until it's approved.
  - Chat messages aren't blocked, but offensive ones are flagged and the recipient can report them in one tap.
- Repeat offenders (3 or more rejected or removed items in 30 days) are automatically flagged for admin review.
- **Existing content:** current usernames, bios and reviews are scanned once. Any offensive items go to the admin moderation queue.
- The Community Guidelines page and the sign-up terms say that offensive content is prohibited.

## User flow
1. A provider edits their profile (bio, what they offer, website) and sets up payouts with their bank account. The checks block anything offensive.
2. When creating a listing, they see "You'll earn about $X" beneath the price.
3. A student finds the listing, favourites the provider, books, and pays with Apple Pay, Google Pay, a card, Klarna or PayPal.
4. uRezource holds the money. After the service, the student confirms (or 3 days pass) and the money is released.
5. The provider's share goes to their bank in about 2–3 days, or they cash out instantly to a debit card for 1.5%.
6. Your cut stays on the platform and is deposited automatically to your bank. The admin Revenue card tracks it.

## UI/UX feel
- Keeps the true-black / light themes, the moss-green accents and the green "uR" wordmark.
- **Money breakdowns:** a calm receipt-style list of price, uRezource fee, processing, tip and "You earn", with the net amount in bold green.
- **Earnings:** a big "Available" number with a "Cash out now" pill button. The instant fee is shown before confirming.
- **Profile editing:** a single scrolling form with character counters. A rejected field gets an inline red note, with no pop-ups.
- **Favourites:** the heart fills with a light haptic tap. My favourites shows provider cards with avatars.

## Implementation phases

### Phase 1: MVP (built now)
- Tiered 15% / 12% / 10% cut taken from the provider's payout. The current 20% buyer fee is removed.
- Processing fees split 50/50.
- "You'll earn" previews and the "How fees work" page.
- All payment methods shown on Stripe's secure checkout page, managed from your Stripe dashboard.
- Bank deposits for providers via Stripe's secure form, plus instant cash-out to a debit card for 1.5%.
- Payout status notifications, and the expanded Earnings page with payout history.
- Admin Revenue card with CSV export. Your cut is deposited automatically by Stripe.
- Provider profile editing (bio, what I offer, tags, website), with the website safety check.
- Favourite Rezourcers, the My favourites list and new-listing alerts.
- Offensive-content blocking across names, bios, reviews, listings, guides and notes, plus the one-time scan of existing content and auto-flagging of repeat offenders.
- Payment updates from Stripe (webhook) for payouts, failures and card disputes.

### Phase 2: In-app wallets & growth
- Apple Pay and Google Pay inside the app, without the browser step. This needs a new native build plus an Apple merchant ID and Google Pay setup.
- Promo codes, and first-booking discounts paid for out of your cut.
- Reduced fees for top providers (for example "Top Rezourcer" pays 1% less).

### Phase 3: Scale & compliance
- Year-end earnings statements for providers.
- Sales tax (GST/HST) on your platform fee once you register for it, and tax reports.
- Multiple payout accounts and payout scheduling for high-volume providers.
- Expansion beyond Canada (other currencies).

## Assumptions
- **Tier boundaries:** $50 and $200, judged on the booking price before tips. An accepted offer or package price is the price used.
- **Processing split:** the "50/50" split is calculated from Stripe's actual fee on each payment and rounded to the cent. Any odd cent goes to the provider.
- **Bookings made under the old 20% fee:** these keep their original terms. The new fees apply only to bookings created after launch.
- **Instant cash-out:** the provider pays the 1.5% fee. Stripe charges you about 1%, so the remaining 0.5% covers failures and support. It's only available on money that has already been released.
- **Method availability:** PayPal, Klarna and Afterpay appear only where Stripe supports them for a Canadian account and for the amount. You enable them in the Stripe dashboard (Settings → Payment methods). If PayPal isn't available for Canadian accounts, it simply won't show. There is no separate PayPal account integration.
- **Wallets in Phase 1:** Apple Pay and Google Pay appear on Stripe's secure checkout page. The native in-app pay sheet is Phase 2.
- **Your deposits:** you add your own bank account in the Stripe dashboard. The app never handles your bank details.
- **Payout schedule:** providers' bank deposits use Stripe's standard daily automatic schedule for Canada (about 2–3 business days).
- **Who sees profiles:** all signed-in students can see provider profiles. Favourites are private to the student who saves them.
- **Website links:** only https links are allowed. Social-media profile links are allowed as the website.
- **Existing scan:** the one-time scan of existing content only flags items for an admin to review. It never deletes anything automatically.
- **Name-change limit:** to stop people getting around the offensive-content checks, providers can change their display name once every 30 days.
- **Payment Protection wording:** this is still called "Payment Protection", not escrow, because the money held isn't a legal escrow account.
- **Live payments:** these keep running on your Stripe test key until you switch to live keys at launch.
