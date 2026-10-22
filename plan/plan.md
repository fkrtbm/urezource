# uRezource: Trust, Safety & Booking Upgrade

Adds payment protection and fraud safeguards to uRezource, a student marketplace for services, rentals and guides at Canadian schools. Booking also gets smoother, with ideas taken from Fiverr, Facebook Marketplace and DoorDash.

## Who it's for
- **Students who buy (Rezourcers):** they want to know their money is safe until the service is actually delivered.
- **Students who provide (Rezourcing):** they want clear bookings, fewer no-shows, tips, and a fair way to settle disputes.
- **Admins:** they need tools to review reports and disputes and to deal with bad actors.

## Core features and experience

### Trust & safety
1. **Payment hold (Fiverr-style)**
   - When a student pays, uRezource holds the money. The provider isn't paid right away.
   - The money goes to the provider when the student marks the booking complete. If the provider marks it complete and the student doesn't dispute within 3 days, it's released automatically.
   - The booking screen shows where the money is: "Held by uRezource", "Releasing on [date]", "Paid out" or "Refunded".
   - Cancelling before release gives a full refund.
   - This is shown as "uRezource Payment Protection", not as escrow. Holding money on the platform isn't a legal escrow account.
2. **Disputes**
   - Students can open a dispute ("Report a problem") on a paid booking up to 3 days after it's marked complete. Opening one stops the money from being released.
   - Reasons to pick from: didn't show up, not as described, poor quality, safety concern, other. A note and photos can be added.
   - Admins see a list of disputes and can release the money, refund it fully, or refund part of it. Both students are notified of the outcome.
3. **Report & block**
   - Any user, listing, guide, review or message can be reported, with a reason.
   - Blocking someone hides their listings and guides, stops their messages, and stops them booking you.
   - Admins work through reports in a queue: dismiss, remove the content, or suspend the account.
   - If a user collects several reports in a short time, their account is flagged for admin review automatically.
4. **Warnings about paying outside the app**
   - If a chat message mentions e-Transfer, Venmo, PayPal, Cash App, crypto, gift cards, WhatsApp or Telegram, or includes a phone number or email address, a warning appears: "Payments made outside uRezource aren't protected."
   - This adds to the existing AI scam checks. Messages aren't blocked, only flagged.
   - Listings and guides that ask for payment outside the app are flagged during moderation.
5. **Safe campus meetups**
   - Each school has a list of suggested public meetup spots, such as the library or student centre, which admins can manage.
   - For rentals and in-person services, these spots appear in the booking and in chat ("Suggest a safe spot").
   - A short list of safety tips is shown before the first in-person booking.
6. **Limits for new accounts**
   - Accounts younger than 7 days, or without school email verification, can only have a few active listings and can't take bookings over $150.
   - Listings and messages from verified students are ranked first.

### Booking experience
7. **Time slots**
   - Providers set weekly availability (days and hours) and a session length for each service listing.
   - Students pick an open slot when booking. Slots that are already booked can't be chosen.
   - Rentals use a start and end date instead.
8. **Live status timeline (DoorDash-style)**
   - Each booking shows its progress as steps: Requested → Accepted → Paid → In progress / Picked up → Completed → Paid out.
   - Each step shows a time.
   - Providers can accept or decline a request, and can mark "On my way" or "Started".
   - Each change creates an in-app notification, and a push alert once alerts are set up.
9. **Tipping**
   - At checkout, or after the booking is complete, students can add a tip: 10%, 15%, 20% or a custom amount.
   - The provider gets 100% of the tip. Tips are released along with the booking payment and appear on the receipt.
10. **Appearance fix (light / dark / system)**
    - The Light, Dark and System buttons in Settings save the choice, but the app always stays dark. There is only one dark colour set and the app is locked to dark mode, so nothing reads the setting.
    - The fix adds a full light colour set and applies the chosen mode across every screen, the tab bar, the status bar and pop-up sheets. The change happens straight away, with no restart.
    - "System" follows the phone's own light/dark setting and switches when the phone switches.
    - The choice is saved to the account, so it applies on every device the student signs in on. It also loads instantly on launch so the screen doesn't flash the wrong colours.
11. **Receipts & alert preferences** (built last session, not yet verified)
    - Every paid booking sends a branded receipt by email.
    - In Settings, students can turn on or off alerts for bookings, messages, new guides at their school, and email receipts.

## User flow
1. A student opens a listing and picks a time slot (or rental dates). They see the safety tips if this is their first in-person booking.
2. They pay through Stripe Checkout, with an optional tip. The money is held, the timeline shows "Paid · Held by uRezource", and the receipt email is sent.
3. The provider accepts and can suggest a safe campus meetup spot in chat. If the chat mentions off-app payment, both students see a warning.
4. The provider marks the booking "Started" and then "Completed". The student gets 3 days to confirm or report a problem.
5. If the student confirms or doesn't respond, the money goes to the provider and the student is asked for a review and a tip. If the student reports a problem, the money stays held until an admin resolves it.
6. At any time, either student can report or block the other from their profile, the chat, or the listing.

## UI/UX feel
- Keeps the current true-black dark theme with moss-green accents and the floating glass tab bar.
- The payment status appears as a calm green "Protected" shield badge on the booking screen and at checkout.
- The timeline is a vertical list of steps with icons. The current step is highlighted in green and future steps are greyed out.
- Off-app payment warnings appear as an amber banner inside the chat bubble. They don't pop up or block the message.
- Report, block and dispute flows open in bottom sheets with simple reason chips. Destructive actions ask for confirmation.
- Picking a time slot uses a scrollable row of days and a grid of time chips, sized for thumbs.

## Implementation phases

### Phase 1: MVP (built now)
- Switch payments to the hold-and-release model: money is released when the booking is completed, or automatically after 3 days, and cancelling before release gives a full refund.
- Disputes, with admin decisions (release, full refund, partial refund).
- Report and block for users, listings, guides, reviews and messages, plus the admin reports queue and automatic flagging.
- Off-app payment warnings in chat and in listing moderation.
- Safe campus meetup spots, admin-managed, with some spots pre-filled for each school, and safety tips.
- Limits for new and unverified accounts.
- Provider weekly availability and slot picking. Rentals use date ranges.
- Live booking timeline, with accept/decline and "On my way" / "Started".
- Tipping at checkout and after completion.
- Fixing the Appearance setting: a working light mode, dark mode and "System" mode on every screen. This is done first, before the new features, so they're built for both looks.
- Checking the receipt emails and alert preferences built last session.

### Phase 2: Selling tools
- "Make an Offer" with counter-offers on rentals and gear (Facebook Marketplace-style).
- Saved searches that send an alert when a matching listing is posted.
- Fiverr-style Basic / Standard / Premium packages, and questions the student answers before booking.
- "Usually replies in X hours" response-time badges for providers, and "Similar listings".

### Phase 3: Reputation & scale
- Seller levels such as "Top Rezourcer", based on completed bookings, ratings and dispute rate.
- Optional ID verification (Stripe Identity) for high-value listings, if fraud shows up.
- Two-way reviews (providers rate students too) and an extended analytics view for admins.

## Assumptions
- Light mode uses an off-white background, dark text and the same moss-green brand colour, slightly darkened so it's easy to read on light backgrounds. Dark mode stays true black, as it is now.
- "System" is the default for new users. Existing users keep whatever they last picked.
- The splash screen and app icon stay black in both modes to match the logo.
- Emails keep their current design whatever mode is chosen.
- Hold period: 3 days after the booking is marked complete. Students can open a dispute until then.
- Bookings that are paid but never marked complete: the money is released automatically 7 days after the scheduled time, unless a dispute is open.
- The platform fee stays at its current percentage and is kept when money is released. Tips have no fee.
- uRezource covers Stripe processing fees and chargebacks under the new model. If a card dispute happens after the provider has been paid, uRezource can take back the provider's payment.
- Partial refunds are only available to admins resolving disputes. Students can't choose a partial refund.
- When Stripe isn't connected (the current demo mode), the hold, release, tips and timeline are simulated in the app so everything can still be tested.
- No ID verification for now. School email verification is enough.
- New account limits: under 7 days old or unverified means at most 3 active listings and bookings of $150 or less.
- Automatic flagging: 3 or more reports from different users within 7 days.
- Blocking is silent. The blocked person isn't told.
- Off-app payment warnings only flag messages; they never block them, so honest conversations aren't interrupted.
- Meetup spots are pre-filled with 2–3 common public places for each school (main library, student centre). Admins can edit them.
- Push alerts for the new timeline steps only work once `google-services.json` is added and a native build is made.
