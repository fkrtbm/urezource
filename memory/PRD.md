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
