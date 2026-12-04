# uRezource — Product Requirements

## Overview
uRezource is a trusted student marketplace for post-secondary students in Canada. Users choose one of three modes:
- **Rezourcing** — providing/lending services
- **Rezourcer** — looking for services
- **Rezourceful** — both

## Platforms & Stack (adapted to environment)
- Mobile: Expo (React Native) — iOS/Android/web via RN Web
- Backend: FastAPI + MongoDB
- Auth: JWT + Argon2 password hashing (email/password)
- LLM: Emergent Universal Key with GPT-5.4-mini for AI request parsing
- Payments: Stripe Connect (test keys, destination charges, 20% platform fee)
- Storage: Emergent Managed Object Storage for photo uploads
- Email: Emergent Resend (verified-student badge)
- Push: Emergent Push (native build only; EMERGENT_PUSH_KEY stays "placeholder" until deploy)

## Data Model (MongoDB)
User, Institution, Category, Listing, Booking, Conversation, Message, Review, Guide, Favorite, Report, AIRequest.

## Key Flows
1. Onboarding: welcome → role select → signup → institution → explore
2. Marketplace: browse/filter listings, listing detail, favorite/report/message
3. Booking: create booking → mock pay (20% platform fee) → complete → review
4. Messaging: conversations tied to listings/bookings
5. AI Match: NL query → GPT-5.4-mini parses intent → matches listings, unmatched saved for admin
6. Provider Dashboard: view my listings from profile
7. Admin: stats, reports, users, unmatched AI demand

8. Guides: free student-written guides; **Group Guides** — primary author adds co-authors by email (create-guide modal, guide/[id] detail with add/remove, avatar stacks + GROUP badge in list); co-authors get a `guide` notification
9. In-app notifications, settings toggles, campus leaderboard, admin dashboard

## Design
iOS-inspired true-black dark mode (#000) with moss-green accent (#7BAF77), floating pill glass tab bar (expo-blur), pill buttons, generous padding. All colors from `src/theme.ts`.

## Status (Iteration 4)
- Group Guides UI complete & tested (backend 66/66, frontend flows verified)
- Dark-mode text-color audit done
- Push registration wired at login + onboarding; requires native build via Publish + google-services.json

## Seeded Data
- 80+ Canadian post-secondary institutions across all provinces
- 15 categories (services, rentals, guides)
- 4 demo users (admin + 3 students), 5 listings, 2 guides


## Status (Iterations 5–6)
- **Auth**: forgot password (emailed reset link → /reset-password?token), change password, delete account (soft, revokes all tokens via JWT `ver` claim), Emergent Google sign-in (POST /auth/session), Sign in with Apple (POST /auth/apple, iOS native build only)
- **Jev (TypeSafe) fast decisions**: listing/guide moderation hold (admin Safety review queue approve/remove), chat scam guard banner, review spam filter, guide auto-tags ✨ (report triage declined by user)
- **Practical features**: edit/pause/delete listings (My Listings), public user profiles, guides search + tag chips + bookmarks, Saved (favourites + guides), booking cancel with refund, pull-to-refresh, empty states, global toasts, offline banner, 401 → login
- **Backend** split into core/models/services/moderation/jev/seed + routes/{auth,listings,bookings,guides,messages,community,admin}; 94 pytest tests passing
- **Expo SDK 57** (RN 0.86, React 19.2); icons via @react-native-vector-icons/ionicons; expo-doctor 20/20
- **EAS build fix**: `app.config.js` wires `google-services.json` only when present (deploy flow supplies it for push)
- Store-readiness notes: push needs Firebase file via Publish flow; a hosted privacy-policy URL is needed for store metadata

## Security audit (Iteration 7) — fixed
- Regex search inputs escaped/capped (ReDoS), Verified Student badge only via school-email code, Stripe webhook requires signing secret (demo /pay disabled once real keys set), co-author emails hidden from everyone but the primary author, login brute-force guard + rate limits on credential endpoints, CORS allowlist. Audit verdict after fixes: pass (118 backend tests).
- Remaining before store launch: set STRIPE_API_KEY/STRIPE_WEBHOOK_SECRET (live), hosted privacy-policy URL, Firebase file via Publish for push.

## Branding
- uR logo (user-provided) set as app icon, Android adaptive icon, splash (black bg), favicon — assets/images/*
- Animated splash overlay (src/AnimatedSplash.tsx) fades/scales logo into app after native splash
- Branded emails: dark header with logo served from GET /api/brand/logo.png (backend/static/logo.png)
- Push prompt: contextual pre-permission alert after first booking / message sent (src/push.ts promptForPushAfterAction); login only registers silently if already granted; max 2 asks, Open Settings when blocked

## Trust, Safety & Booking Upgrade (Phase 1 — built)
- Theme: light/dark/system palettes in src/theme.ts (`themed()` lazy styles, `themeStore`), root Stack re-keys on change; pref cached in AsyncStorage + saved to account (PATCH /auth/me theme)
- Payment Protection: separate charges & transfers (no destination charge). payout_status none/held/releasing/paid_out/refunded/disputed. Customer confirm → release now; provider complete → release_at = +3d; paid but never completed → auto_release_at = scheduled+7d. Background release loop every 10 min (routes/bookings.release_loop)
- Timeline (booking.timeline[]), accept/decline, progress (on_my_way/started/picked_up), tips at checkout + after completion (100% to provider), disputes (POST /bookings/{id}/dispute) + admin resolve (release/refund_full/refund_partial)
- Reports (listing/guide/user/message/review) + admin actions (dismiss/remove_content/suspend_user), auto-flag 3+ distinct reporters/7d, blocks (hide listings/guides, stop messages/bookings)
- Off-app payment warnings (trust.offapp_signals) on messages; listings/guides asking for off-app payment are held
- Meetup spots per school (defaults + admin CRUD), safety tips sheet before first in-person booking
- New-account limits (<7d or unverified): max 3 active listings, provider bookings ≤ $150; verified-first listing ranking
- Weekly availability + slot picker (services), date range (rentals); GET /listings/{id}/slots
- Receipt email includes tip; alert prefs notify_guides / notify_receipts

## Phase 2 (partial) — built
- Make an Offer on every paid listing (routes/market.py): offers with counter-offers (turn-based), accept locks price (accepted_cents), book with offer_id at the offer price (offer → booked). Screens: (app)/offers.tsx, OfferCard/MakeOfferSheet in src/offers.tsx, listing detail "Make an offer"
- Saved searches: /saved-searches CRUD, fan-out notification kind saved_search (in-app + push) on new active listing or admin approval. Explore bell button, (app)/saved-searches.tsx
- uR logo (BrandLogo) on welcome/login/signup; full-screen YouTube-style splash zoom (src/AnimatedSplash.tsx)
- Payments: user chose Stripe (not Square) but skipped key entry → still demo mode. When key added: also create webhook endpoint + STRIPE_WEBHOOK_SECRET

## Phase 2 (cont.) — built & tested (iter11)
- Similar listings: GET /listings/{id}/similar (other providers, same category/type, same school + verified ranked higher), carousel on listing detail
- Reply-time badges: messages record reply delay (median of last 30) → users.reply_minutes; shown after ≥3 replies on listing detail + public profile
- Booking packages (Basic/Standard/Premium, max 3) + up to 5 pre-booking questions; booking requires package_tier + answers; accepted offer price overrides package
- Stripe: user chose Stripe; key still not provided (demo mode). Next: request STRIPE_API_KEY, then auto-create webhook endpoint for STRIPE_WEBHOOK_SECRET
- Brand: Wordmark now colours only "uR" green (src/ui.tsx Wordmark + email header)
- Provider Earnings: GET /api/earnings (held/upcoming/paid_out/tips/lifetime + upcoming & recent rows), screen (app)/earnings.tsx, Profile → Earnings
- REAL STRIPE (test key) live: core.py load_dotenv(override=True) so managed .env beats stale pod env. Connect uses Accounts v2 (StripeClient.v2.core.accounts, recipient config w/ stripe_transfers; account_links v2). Checkout requires provider transfers status active. POST /bookings/{id}/sync-payment confirms Checkout (booking + tip sessions) without webhook; webhook still supported once STRIPE_WEBHOOK_SECRET is set. Demo /pay disabled when Stripe configured.

## Expo SDK 58 upgrade (done)
- expo ^58, react-native 0.88.0, react 19.3.0, expo-router ~58.0.26; expo-doctor 20/20 passed
- Removed StatusBar backgroundColor prop (removed in RN 0.87+). web.output stays "single" (SDK 58 defaults to server otherwise)
- ESLint import/namespace false positives for expo-splash-screen/expo-notifications after upgrade (runtime OK)

## Iteration 12 — Revenue & Provider Profiles Phase 1 (TESTED)
- Tiered fee 15/12/10% (fees.py), processing split 50/50, instant cash-out 1.5% (min $0.60); refunds come off price first then tip (fees.booking_breakdown), used by provider share, earnings, admin revenue + CSV.
- Slots and admin revenue day/month use America/Toronto time. Multiple partial refunds accumulate.
- Edit profile (bio/offer/skills/website), favourite providers, Earnings screen, Admin Revenue + CSV (web download).
- Tests: backend/tests/test_iteration12_revenue_profiles.py + test_iteration12b_refund_tz_fixes.py (39 pass, run -n0).
- Next: Apple Pay/Google Pay (P1), promo codes (P2), reduced fees for top providers (P2), test isolation (P3).

## Iteration 13 — Promo codes, first-booking discount, wallets (TESTED)
- Apple Pay + Google Pay: kept hosted Stripe Checkout (user choice); enabled both in the Stripe default payment method configuration; pay sheet shows wallet hint.
- Automatic $5 first-booking discount + admin promo codes (percent / fixed), best single discount wins, capped at uRezource's cut (routes/promos.py). Provider pay never changes. Old checkout sessions are expired on re-checkout; charged discount read from session metadata.
- Admin: Promo codes card (src/AdminPromos.tsx), Revenue shows discounts. Receipt email shows discount.
- Tests: tests/test_iteration13_promos_discounts.py (60 pass with iteration 12 suites, -n0).

## Iteration 14 — Security fixes + promo limits
- Stripe Connect refresh/return URLs use secret single-use 30-min tokens (db.connect_link_tokens); expired → friendly 410 page. No uid in URLs.
- Private uploads: dispute photos (and purpose=dispute|chat uploads) only via signed short-lived links (core.private_file_url) or Bearer of allowed user/admin; others 404. Existing dispute photos migrated at startup. Public images unchanged. (No chat attachments exist in the app yet.)
- Promo limits: expires_on (Toronto end of day), max_uses, once_per_user, min_amount_cents; uses counted when paid, never returned; open checkouts hold a use (db.discount_holds, unique booking_id + sparse unique ukey for first-booking/once-per-student) released on re-checkout/cancel/decline/24h expiry. Admin edit limits + status/tags.

## Iteration 16 — Simple seller payouts, new commission, business website, verified sign-up
- Removed stray garbled-name file in /app/frontend that broke the iOS publish tarball.
- Commission v3: 20% ≤$50, 17.5% ≤$200, 15% over (fees.TIERS); rate locked per booking (cut_bps); legacy bookings use TIERS_V2.
- Stripe v2 recipient accounts with dashboard "none" (no seller Stripe login); legacy express accounts replaced on next "Get paid". Checkout no longer requires provider payouts; released shares go to payout_status awaiting_bank and pay_waiting() sends them when the seller becomes ready (via /stripe/connect/status). Reminders on first paid booking + money waiting; admin alert after 60 days.
- Profile "Get paid" card states: not_set_up / checking / needs_more / ready. Earnings shows "Waiting for your bank details".
- Business website button on public profiles (https only).
- Verified sign-up: school email (personal mail rejected) + phone (+1, unique) → 6-digit code by email (Resend) or SMS (Twilio Verify; needs TWILIO_ACCOUNT_SID/TWILIO_AUTH_TOKEN/TWILIO_VERIFY_SERVICE). (auth)/verify.tsx; (app)/_layout gate on needs_verification.

## Iteration 18 — Clean slate, QA fixes, monetization engine (TESTED)
- DB wiped to a clean slate (backup in /app/backups/pre_clean_*); only admin@urezource.ca remains. scripts/clean_slate.py. Demo seed code removed.
- tests/conftest.py: session fixture users (maya/sara/liam, pre-verified, fake payout-ready) + promo codes; deletes everything a test run created. Outdated tests skipped with reasons (OUTDATED map).
- Fixed: core.get_optional_user passed creds as request (500s on personalised public endpoints); listing/[id] moved into the (app) stack (back-nav jitter); push prompt waits and never stacks; school-email placeholder follows the user's domain.
- Fees v4 (fees.py): guides 20%, services 18%, rentals 15%, Pro 8%; buyer pays 3% service fee, seller pays the rest; rentals +$1.50 Trust & Protection fee (platform). Discounts capped at the fee minus Stripe processing.
- Destination charges (transfer_data + application_fee_amount): in-app Stripe payment sheet on native (src/stripePay.native.ts, POST /bookings/{id}/payment-sheet), hosted Checkout on web. Seller payout accounts set to MANUAL payouts; release → flush_payouts() sends the released share to the bank (Payment Protection kept). Refunds use reverse_transfer + refund_application_fee.
- Gating: paid listings of sellers who aren't payout-ready → status pending_payouts (max 3 drafts, hidden, owner-only), auto-published when ready; booking an unready seller → 409. Role switch to a seller role prompts payout setup.
- uRezource Pro $7.99 CAD/mo (routes/billing.py, Stripe Billing hosted Checkout, lookup key urezource_pro_monthly_cad_799): 8% rate, Pro badge (src/pro.tsx), ranked above free listings. Cancel at period end / resume.
- Boosts $2.99 / 7 days (POST /listings/{id}/boost, /boosts/{id}/sync), feed: boosted > Pro > verified > newest.
- GET /api/payments/config serves STRIPE_PUBLISHABLE_KEY (needed for the in-app sheet; without it native falls back to the hosted page). Apple/Google Pay in the sheet need a native build + merchant setup.
- Backlog: school-only promo codes, scheduled promo starts, per-code reports; admin views of who opened private files; bank-change alerts; expiring view-only links.

## iOS build fix (pod install)
- @stripe/stripe-react-native 0.81 resolves the Stripe iOS SDK via Swift Package Manager, which requires dynamic frameworks; Expo builds pods statically → `pod install` failed on EAS. The official `@stripe/stripe-react-native` config plugin with `disableSPM: true` (app.json plugins) adds `$StripeDisableSPM = true` to the Podfile so Stripe resolves through CocoaPods. Also set ios.infoPlist.ITSAppUsesNonExemptEncryption=false.

## Iteration 20 — Store readiness, wallets, school promos, boost results
- Public legal pages: GET /api/legal/privacy, /api/legal/terms (HTML, contact fkrtbmbusiness@gmail.com); Settings opens them in the browser and shows the contact email.
- Reviewer demo (backend/reviewer.py, startup): reviewer@urezource.ca (password in .env REVIEWER_PASSWORD) + Sample Seller with 3 "reviewer_demo" listings visible only to is_reviewer/admin; demo bookings auto-accepted and paid without Stripe.
- Apple Pay / Google Pay in the payment sheet: Stripe plugin merchantIdentifier merchant.com.emergent.studentmarketplace.sy9vox, enableGooglePay; initStripe merchantIdentifier; sheet applePay/googlePay (testEnv for pk_test). Needs Merchant ID registered in Apple + Stripe Apple Pay certificate. Native build only.
- Promo codes limited to schools (institution_ids/names; error "only for students at X"); GET /admin/promo-codes/{id}/report (uses, students, discount, booking value, by school, recent). Admin UI: SchoolPicker + PromoReport.
- Boost results: daily listing views (listing_views, counted on non-owner GET /listings/{id}); GET /listings/{id}/boost-results (views/saves/requests during each boost vs the same span before). My Listings → "Boost results".

## iOS signing fix (pending Apple setup)
- Removed `merchantIdentifier` from the @stripe/stripe-react-native plugin (it adds the Apple Pay in-app-payments entitlement, which the current provisioning profile lacks) and removed `ios.usesAppleSignIn` (Apple sign-in was removed). Re-add merchantIdentifier "merchant.com.emergent.studentmarketplace.sy9vox" once the Merchant ID is registered in Apple Developer + Stripe and iOS credentials are regenerated with Apple Pay. Google Pay stays enabled.

## Iteration 22 — Apple Pay on, payment review fixes, clean-up, small student features
- Apple Pay re-enabled: app.json Stripe plugin has merchantIdentifier merchant.com.emergent.studentmarketplace.sy9vox again (adds the in-app-payments entitlement; iOS signing profile must carry Apple Pay). Needs a new iOS build; real-device only.
- Payment fixes (routes/bookings.py): re-paying first syncs earlier attempts (no double charge; 409 while a payment is still confirming); cancel/decline also cancels the open in-app PaymentIntent, and a payment that lands on a cancelled booking is auto-refunded; free listings (and reviewer samples) confirm without a card (_no_charge → {free|demo}); card minimum $0.50; tips after payment use the in-app sheet on native (kind tip_sheet, stripe_tip_pi_ids) and are tracked as late_tip_cents (never part of a booking refund; paid-out destination-charge tips are sent on to the bank); webhook events are marked processing/failed/done so a failed event is retried (no hard deletes).
- Frontend: src/payHosted.ts shared by stripePay.ts / stripePay.native.ts; honest toasts when the hosted page is only opened; booking page: Message button, Book again, formatted rental dates; SlotPicker opens on first day with a free time.
- Reviewer sample leftovers fixed (accepted step, slots hidden from non-reviewers, tutoring hours match slots).
- Clean-up: lint errors/unused imports fixed, extra Mongo indexes (best-effort), unused backend imports removed.
- Known/not done: pytest fixtures still collide under xdist (-n 2) → run suites with -n 0. Store risk: Pro and boosts are digital purchases paid by Stripe, Apple may require In-App Purchase for those on iOS.

## Iteration 23 — Calendar, saved cards, Book again row
- Store in-app purchases (RevenueCat) SCRAPPED by user after hearing limits (no consumables; Pro only verifiable on the phone). RevenueCat account is connected (project proj9ee54db9) but nothing was provisioned (/setup never called). Pro and boosts stay on Stripe in the apps (user accepted App Store / Play rejection risk for boosts).
- Add to calendar: src/calendar.ts (expo-calendar/legacy createEventInCalendarAsync, native only), button on confirmed/in-progress bookings; get_booking returns listing_location + slot_minutes. app.json has expo-calendar plugin. Untested on device.
- Saved cards: billing.sheet_customer / checkout_customer attach the Stripe customer (+ ephemeral key) to booking, tip and boost payments; GET/DELETE /api/payments/cards; src/SavedCards.tsx in Profile. In-app sheet tick box untested on device.
- GET /api/rebook-suggestions + "Book again" row on Explore (completed bookings, live listing, not blocked).
- Booking page loads via useFocusEffect (fixes last lint error). Tests: tests/test_iteration23_cards_rebook.py (14), run with -n 0.
- Tester note: bookings missing fee fields (hand-inserted test docs) show $NaN totals; not fixed.

## Iteration 24 — Booking reminders, favourite sellers first, NaN guards
- GET /api/booking-reminders (confirmed/in_progress, today or tomorrow, Toronto date) + banner on Explore (reminder-<id>).
- Favourite sellers (already existed: favorite_providers, profile-favorite-btn, new-listing notifications): /api/listings now returns from_favorite and ranks those right after boosted; "♥ Favourite seller" tag on Explore; Explore reloads on focus.
- Bookings list fee line now uses v4 buyer fee + protection (was platform_fee_cents → $NaN on v4 bookings); money() guards missing values.
- Tests: tests/test_iteration24_reminders_favs.py (8). Preview-only so far: needs Publish to reach production.

## Iteration 25 — Open / Closed LED sign
- users.order_status: "open" | "closed" | "off" (PATCH /api/auth/me). public_user returns order_status (null unless open/closed); GET /listings/{id} returns provider_order_status.
- src/OpenSign.tsx (dark board, glowing green OPEN / red CLOSED). Shown on public profile, listing provider row, and own Profile card (order-status-card, chips order-status-open/closed/off; hidden for role_mode "rezourcing"). Label only: does not block bookings.
- Self-tested via API + web preview on own Profile; sign on listing page and public profile not visually checked. No pytest added.
- FOUND, NOT CHANGED: app/(auth)/login.tsx shows a "Demo accounts" box with the admin email and password to everyone (maya account no longer exists).
- Dec 2026: Removed demo-account hint from login; profile hides school-email verify when already confirmed at sign-up, and pre-fills the email otherwise.
