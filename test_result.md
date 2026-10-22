#====================================================================================================
# START - Testing Protocol - DO NOT EDIT OR REMOVE THIS SECTION
#====================================================================================================

# THIS SECTION CONTAINS CRITICAL TESTING INSTRUCTIONS FOR BOTH AGENTS
# BOTH MAIN_AGENT AND TESTING_AGENT MUST PRESERVE THIS ENTIRE BLOCK

# Communication Protocol:
# If the `testing_agent` is available, main agent should delegate all testing tasks to it.
#
# You have access to a file called `test_result.md`. This file contains the complete testing state
# and history, and is the primary means of communication between main and the testing agent.
#
# Main and testing agents must follow this exact format to maintain testing data. 
# The testing data must be entered in yaml format Below is the data structure:
# 
## user_problem_statement: {problem_statement}
## backend:
##   - task: "Task name"
##     implemented: true
##     working: true  # or false or "NA"
##     file: "file_path.py"
##     stuck_count: 0
##     priority: "high"  # or "medium" or "low"
##     needs_retesting: false
##     status_history:
##         -working: true  # or false or "NA"
##         -agent: "main"  # or "testing" or "user"
##         -comment: "Detailed comment about status"
##
## frontend:
##   - task: "Task name"
##     implemented: true
##     working: true  # or false or "NA"
##     file: "file_path.js"
##     stuck_count: 0
##     priority: "high"  # or "medium" or "low"
##     needs_retesting: false
##     status_history:
##         -working: true  # or false or "NA"
##         -agent: "main"  # or "testing" or "user"
##         -comment: "Detailed comment about status"
##
## metadata:
##   created_by: "main_agent"
##   version: "1.0"
##   test_sequence: 0
##   run_ui: false
##
## test_plan:
##   current_focus:
##     - "Task name 1"
##     - "Task name 2"
##   stuck_tasks:
##     - "Task name with persistent issues"
##   test_all: false
##   test_priority: "high_first"  # or "sequential" or "stuck_first"
##
## agent_communication:
##     -agent: "main"  # or "testing" or "user"
##     -message: "Communication message between agents"

# Protocol Guidelines for Main agent
#
# 1. Update Test Result File Before Testing:
#    - Main agent must always update the `test_result.md` file before calling the testing agent
#    - Add implementation details to the status_history
#    - Set `needs_retesting` to true for tasks that need testing
#    - Update the `test_plan` section to guide testing priorities
#    - Add a message to `agent_communication` explaining what you've done
#
# 2. Incorporate User Feedback:
#    - When a user provides feedback that something is or isn't working, add this information to the relevant task's status_history
#    - Update the working status based on user feedback
#    - If a user reports an issue with a task that was marked as working, increment the stuck_count
#    - Whenever user reports issue in the app, if we have testing agent and task_result.md file so find the appropriate task for that and append in status_history of that task to contain the user concern and problem as well 
#
# 3. Track Stuck Tasks:
#    - Monitor which tasks have high stuck_count values or where you are fixing same issue again and again, analyze that when you read task_result.md
#    - For persistent issues, use websearch tool to find solutions
#    - Pay special attention to tasks in the stuck_tasks list
#    - When you fix an issue with a stuck task, don't reset the stuck_count until the testing agent confirms it's working
#
# 4. Provide Context to Testing Agent:
#    - When calling the testing agent, provide clear instructions about:
#      - Which tasks need testing (reference the test_plan)
#      - Any authentication details or configuration needed
#      - Specific test scenarios to focus on
#      - Any known issues or edge cases to verify
#
# 5. Call the testing agent with specific instructions referring to test_result.md
#
# IMPORTANT: Main agent must ALWAYS update test_result.md BEFORE calling the testing agent, as it relies on this file to understand what to test next.

#====================================================================================================
# END - Testing Protocol - DO NOT EDIT OR REMOVE THIS SECTION
#====================================================================================================



#====================================================================================================
# Testing Data - Main Agent and testing sub agent both should log testing data below this section
#====================================================================================================
## Iteration 4 (main agent) — Group Guides UI + Dark mode audit
- Added frontend: app/(app)/create-guide.tsx (modal; title/body/tags/co-author emails -> POST /api/guides), app/(app)/guide/[id].tsx (detail; author+co-author avatars; primary author can add via POST /api/guides/{id}/co-authors and remove via DELETE /api/guides/{id}/co-authors/{co_id}; co-author can remove self), src/Avatars.tsx, guides tab shows "+" (testID new-guide-btn), GROUP pill + avatar stacks, taps open detail.
- Fixed missing text colors (dark mode) on headers in admin, ai-search, conversation, leaderboard, notifications, settings, create-listing, listing detail.
- registerForPush now also called after onboarding institution step.
- Needs testing: backend guides endpoints regression (create with co_author_emails, add/remove co-author, 403 non-author, 404 unknown email, 409 duplicate), plus full frontend flow above. Smoke-tested manually via screenshot: create -> detail works with maya adding liam.

## Iteration 5 (main agent) — Forgot password, social login, Jev, polish, backend router split
BACKEND (server.py split into core.py, models.py, services.py, moderation.py, jev.py, seed.py, routes/{auth,listings,bookings,guides,messages,community,admin}.py — all 66 prior tests pass):
- Auth: POST /auth/forgot-password (always 200, emails link PUBLIC_APP_URL/reset-password?token=...), POST /auth/reset-password {token,new_password} -> returns access_token+user, POST /auth/change-password {current_password,new_password}, DELETE /auth/me {password} soft-deletes (anonymizes, hides listings; login then 410), POST /auth/session {session_id} (Emergent Google exchange), POST /auth/apple {identity_token}. JWT issued before password_changed_at is rejected (401).
- Listings: PATCH /listings/{id} now partial (ListingUpdateIn) incl. status active|paused; GET /favorites/ids; reviews with status held excluded from rating.
- Bookings: GET /bookings/{id}; cancel now 409 unless pending/confirmed, refunds paid bookings (payment_status refunded; Stripe Refund when PI present); notifications on pay/complete/cancel.
- Guides: GET /guides?q&tag&author_id, GET /guides/tags, GET /guides/bookmarks, POST /guides/{id}/bookmark toggle, POST /guides/suggest-tags {title,body}, DELETE /guides/{id}.
- Users: GET /users/{id} public profile (listings, guides, reviews, stats).
- Admin: GET /admin/moderation (held listings/guides/reviews), POST /admin/moderation/{kind}/{id} {action: approve|remove}, POST /admin/reports/{id}/resolve, stats.held.
- Jev (moderation.py): listing/guide text classified on create/edit -> status "held" + held_reason when prohibited (e.g. "I will write your essay and take your exam" -> academic_dishonesty); messages get scam_warning bool (e-transfer-me-directly -> true); reviews with spam -> status held; suggest-tags returns tags+category_slug. All degrade to ai_screened:false if Jev down.
- Conversations list now includes `unread` count; /notifications/unread-count also returns `messages`.
FRONTEND: login has Forgot password link + Google/Apple SocialButtons (Apple iOS-only native build); (auth)/forgot-password.tsx, (auth)/reset-password.tsx (?token=); index.tsx handles #session_id; global toast + offline banner (src/toast.tsx) replaces all alert(); api.ts handles 401 -> login; settings Account & security (change password, delete account inline confirm); my-listings.tsx (edit/pause/resume/delete; held badge); create-listing edit mode (?id=); saved.tsx (favorites + bookmarked guides); user/[id].tsx public profile (linked from listing provider row, guide author names, chat header); guides tab search + tag chips + bookmark; create-guide ✨ suggest tags; conversation scam banner; booking cancel confirm + refund note; admin safety review queue with approve/remove.

## Iteration 5b (main agent) — fixes after tester + Expo SDK 57 upgrade
- Fixed: JWT revocation now via `token_version` claim (`ver`) bumped on reset/change/delete (no timestamp race). Fixed DELETE /auth/me 500 (apple_sub unique index now partial on string; delete uses $unset). Deleted accounts keep email so login returns 410. Backend: 94/94 tests pass (incl. new tests/test_iteration5_features.py).
- Upgraded Expo SDK 54 -> 57 (RN 0.86, React 19.2, expo-router 57, reanimated 4.5). Replaced @expo/vector-icons with @react-native-vector-icons/ionicons (+config plugin), removed newArchEnabled/edgeToEdgeEnabled from app.json, StyleSheet.absoluteFillObject -> absoluteFill. expo-doctor 20/20.
- Frontend Playwright pass for iteration-5 features still owed (backend already verified).

## Iteration 5c (main agent) — EAS build fix
- EAS Android build failed at PREBUILD: app.json android.googleServicesFile pointed to ./google-services.json which isn't in the repo. Fix: removed from app.json; new frontend/app.config.js sets android.googleServicesFile only when the file exists (verified via `npx expo config` with/without the file). Also quoted METRO_CACHE_ROOT in frontend/.env and replaced placeholder mailto with in-app support form. deployment_agent: no blockers.

## Iteration 7 (main agent) — Security audit fixes
- SEC-001: all user-supplied search terms (listings q, guides q/tag, institutions q, AI keywords) now go through core.safe_regex (re.escape + 64-char cap) -> no ReDoS.
- SEC-002: PATCH /auth/me no longer sets verified_school (badge only via /verify/* code flow); unknown institution -> 404.
- SEC-003: /stripe/webhook rejects (503) when STRIPE_WEBHOOK_SECRET is unset/placeholder; otherwise requires a valid Stripe signature (400 on bad sig). POST /bookings/{id}/pay (demo) returns 410 once real Stripe keys are configured.
- SEC-004: co-author emails stripped from all public responses (GET /guides, /guides/{id} for non-authors, /users/{id}); primary author still sees them (needs them to manage co-authors).
- Hardening: login brute-force guard (10 failed attempts per IP+email / 5 min -> 429; successes don't count), rate limits on signup/forgot/reset/session/apple; CORS allowlist (PUBLIC_APP_URL, localhost, *.emergentagent.com) with allow_credentials=False.
- Backend 94/94 tests pass.

## Iteration 8 (main agent) — Trust, Safety & Booking Upgrade + light/dark theme + receipts/alert prefs
BACKEND: routes/bookings.py rewritten (hold→release, timeline, accept/decline/progress/complete/cancel/dispute/tip, slots, separate charges+transfers on Stripe, demo mode when Stripe not configured). New trust.py, routes/safety.py (POST /reports, /blocks CRUD, GET /blocks/status/{id}, GET /meetup-spots). Admin: /admin/disputes (+resolve), /admin/reports?status, POST /admin/reports/{id}/resolve {action}, /admin/flagged-users, /admin/users/{id}/unsuspend, /admin/meetup-spots CRUD. Messages: offapp_warning; blocked → 403. Listings: new-account limits, verified-first sort, off-app payment → held; weekly_availability. Suspended users get 403. Reviews now set booking.reviewed=True (status stays completed).
FRONTEND: theme system (light/dark/system) via themed(); src/Sheet.tsx, src/safety.tsx (ReportSheet, SafetyTipsSheet), src/booking-ui.tsx (SlotPicker, RentalDatePicker, TipPicker, ProtectionBadge, Timeline, DisputeSheet, MeetupSpotsSheet, AvailabilityEditor), src/AdminSafety.tsx; listing/booking/conversation/user/guide/admin/create-listing/settings updated.

## Iteration 12 (main agent)
- Wordmark: only "uR" green. Earnings: GET /api/earnings + (app)/earnings.tsx.
- Real Stripe test key active; Connect via Accounts v2; sync-payment endpoint; demo pay disabled.
