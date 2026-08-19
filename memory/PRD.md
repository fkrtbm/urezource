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
- Payments: Stripe scaffolded (mock endpoint for now — real Stripe keys can be plugged in)
- Storage: base64/URL — Emergent Object Storage can be wired for uploads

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

## Design
Tactile/playful personality, Moss Green (#577A55) + Sunny Yellow (#EAB459) palette, pill buttons, generous padding.

## Seeded Data
- 80+ Canadian post-secondary institutions across all provinces
- 15 categories (services, rentals, guides)
- 4 demo users (admin + 3 students), 5 listings, 2 guides
