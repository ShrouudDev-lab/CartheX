# Architecture

**Style:** Django 5.2 modular monolith. Server-rendered templates, plain CSS, no JavaScript, no public API yet.
**Database:** SQLite for development; PostgreSQL via `POSTGRES_*` variables (NOT yet tested on PostgreSQL).
**Language/stack:** Python + Django (stack decision #1 accepted 2026-11-26).

## Apps
- `accounts`: custom `User`, registration, login/logout, password reset, SMS phone verification (`PhoneVerification`), throttling (`accounts/throttle.py`), pluggable SMS backend (`accounts/sms.py`, console backend in dev).
- `sellers`: seller application, ID documents (private storage), reviewer queue, append-only history, access log, public seller page, `purge_id_documents` command.
- `config`: settings, URLs, WSGI/ASGI.

## Request flow (seller verification)
member (phone verified) -> `/vendeurs/devenir-vendeur/` -> `SellerProfile.submit` (atomic) -> reviewer at `/vendeurs/revue/` -> `SellerProfile.decide` -> `VerificationEvent` row -> badge on public page when approved.

## Private files
`PrivateStorage` writes under `PRIVATE_MEDIA_ROOT` (outside any public path), random names, no public URL. Only `sellers.views.document_download` serves them (owner or reviewer; others get 404; every access logged).

## Not built yet
Listings, cart, orders, payments, delivery, COD confirmation queue, AI risk review, notifications, API, front-end framework, i18n wrappers (UI text is hard-coded French).
