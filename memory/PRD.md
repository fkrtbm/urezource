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
