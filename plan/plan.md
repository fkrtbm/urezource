# uRezource — Simple Seller Payouts, Business Website Links & Verified Sign-up

Sellers get paid by adding their bank details once in a short form. They never create or manage their own Stripe account. uRezource keeps a 15–20% commission and the seller gets the rest, Amazon-style.
Sign-up requires a school email and a phone number, both confirmed with a one-time code. The publishing failure is also fixed.

## Who it's for
- **Rezourcers (sellers):** get paid with no Stripe account to manage, and can show their business website on their profile.
- **Students (buyers):** one normal checkout for every listing. They can pay even if the seller hasn't added bank details yet.
- **The founder (admin):** keeps a 15–20% commission on every booking and gets a marketplace of verified students.

## Core features and experience

### 1. Publishing fix
- The last iOS build failed because a stray file with an unreadable, garbled name sits in the app's frontend folder. The build can't package it ("Failed to upload the project tarball… ENOENT").
- That file is removed, and the publishing check runs again until it passes.

### 2. "Get paid" for sellers (no Stripe account of their own)
- Profile → **Get paid** opens a short Stripe-hosted form with uRezource branding, inside the app. The seller enters:
  - their legal name, date of birth and address
  - their Canadian bank account
- It takes about 2 minutes. Stripe runs the identity check the law requires.
- Sellers get **no Stripe login and no Stripe dashboard**. uRezource manages the account for them in the background.
- The app shows a clear status: "Not set up", "Checking your details", "Ready to get paid" or "Stripe needs one more thing".
- Sellers who already started the old payout setup are asked to complete the new form once.

### 3. Sell first, get paid once details are added
- Sellers can list and accept bookings right away.
- Students can pay any seller with the normal checkout. The money is held safely by uRezource, as it is today.
- When a booking is released, the seller's share is sent to their bank. If bank details are missing, the share waits and is sent as soon as they're added.
- Sellers are reminded to add bank details when they get their first paid booking, and again when money is waiting for them.
- Earnings shows "Waiting for your bank details" for money that's ready but can't be sent yet.

### 4. New commission: 15–20%
- **20%** on bookings up to $50
- **17.5%** on bookings from $50.01 to $200
- **15%** on bookings over $200
- The card processing fee (about 2.9% + 30¢) is still split 50/50 between the seller and uRezource.
- Students still pay exactly the listed price, plus any tip. Tips still go 100% to the seller.
- The "How fees work" page, the seller's earnings breakdown and the admin revenue totals all use the new rates.
- Promo codes and the $5 first-booking discount still come out of uRezource's commission, so sellers' earnings are unchanged.

### 5. Business website on Rezourcer profiles
- Profiles already have an optional website field. It becomes a clearly labelled **"Business website"** button on the public profile, showing the site name (e.g. sara-tutors.ca).
- Only full, secure (https) web addresses are accepted. Tapping it confirms before leaving the app.

### 6. Verified sign-up: school email + phone number
- Sign-up asks for name, **school email**, **phone number** (required), password and school.
- The email must belong to a Canadian post-secondary school. It's checked against the school's email domains.
- The student then picks where to get a 6-digit code: **email** or **text message**. They enter the code to finish signing up. The code expires after 10 minutes and can be resent after 60 seconds.
- The account becomes "school verified" once the code is confirmed.
- Google and Apple sign-in still work. Afterwards the student is asked for their school email and phone and confirms with a code before using the app.
- Existing accounts are asked once, on their next visit, to add a phone number and confirm their school email.

## User flow
- **New student:** Sign up → school email, phone, password, school → choose email or text → enter the 6-digit code → verified → browse and book.
- **Seller getting paid:** Profile → Get paid → short Stripe form (identity + bank) → back in the app showing "Ready to get paid". Held earnings are sent automatically.
- **Student paying:** Book → Pay → Stripe checkout with Apple Pay, Google Pay or card. It works the same whether or not the seller has added bank details.
- **Visitor on a profile:** sees "Business website" → taps → confirms → the site opens.

## UI/UX feel
- Fits the existing true-black dark and off-white light themes with moss-green accents.
- The "Get paid" card is simple: one status line, one button and a short note that uRezource never sees full bank details.
- The code screen has six large boxes and fills the code automatically on supported phones. It shows a resend timer and has a "Use email instead" / "Use text instead" switch.
- Error messages are short and specific, for example "Use your school email (e.g. name@mail.utoronto.ca)" or "That code has expired — we sent a new one".

## Implementation phases
- **Phase 1 (MVP — built now):** everything above. That covers:
  - the publishing fix
  - seller "Get paid" with no Stripe login
  - paying before the seller has bank details, with the share sent once they're added
  - the 20/17.5/15% commission
  - the business website button
  - school-email + phone sign-up with a code by email or text
  - asking existing users once to verify
- **Phase 2:**
  - the Stripe form shown directly inside the app screen, not as a pop-up page (needs a new native build)
  - sellers can see their payout schedule and history in more detail
  - admin controls for approving schools whose email domains aren't recognised
- **Phase 3:**
  - reduced commission for top-rated Rezourcers
  - instant cash-out in the new setup
  - tax summaries (yearly earnings report) for sellers

## Assumptions
- **Sellers still have to prove who they are.** Canadian law and Stripe require name, birth date, address and bank details before anyone can be paid. This can't be skipped, only made short.
- uRezource owns and manages the sellers' payout accounts, so sellers never see Stripe. In return, uRezource is responsible for refunds, chargebacks and Stripe's fees on the platform side, as it is now.
- The hold-then-release model stays: money waits with uRezource until the booking is complete.
- Money for sellers who never add bank details stays held. If it waits more than 60 days after release, the admin is alerted to follow up or refund.
- Tier boundaries: up to $50.00 = 20%, $50.01–$200.00 = 17.5%, over $200 = 15%. These apply to new bookings only; existing bookings keep their old rates.
- School email domains come from the app's list of Canadian schools. If a school's domain isn't recognised, the student can still sign up but isn't "school verified" until an admin approves it.
- **Text-message codes use Twilio**, which needs a Twilio account. Its Account SID, Auth Token and Verify Service ID are collected securely when building starts. Until they're added, email codes work and the text option shows as unavailable.
- Phone numbers must be Canadian or US numbers (+1). Each phone number can be used by only one account.
- Codes are 6 digits, expire after 10 minutes, and are limited to 5 tries and 5 sends per hour.
- The Stripe test key stays in place. The sellers' test payout accounts created so far are replaced by the new kind the next time each seller opens "Get paid".
