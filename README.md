# CartheX — MVP (Django)

Marketplace tunisienne de confiance. Pilot: Gafsa. Plan: see the "MVP Backlog and 12-Week Plan" doc.

## Architecture
```
Browser ──:8080──> frontend (nginx, web/) ──/api/──> backend (gunicorn + Django, :8000) ──> db (PostgreSQL 16)
                   └──────── frontend-net ────────┘  └──────────── backend-net ────────────┘
```
- `web/`: small single-page app (HTML, CSS, JavaScript, no framework) for reading and managing listings
- `config/`: Django settings and URLs; `config/api_urls.py` maps `/api/`
- `accounts/`, `sellers/`, `listings/`, `orders/`, `dashboard/`: Django apps (the server-rendered site on :8000)
- `listings/api.py`: the JSON REST API used by `web/`

Quick start with Docker: see [Run](#run-wsl2--ubuntu). Without Docker: see below.

## Screenshots (`web/`)
| Listings | Signed in as a seller |
|---|---|
| ![Listings](docs/screenshots/accueil.png) | ![Signed in](docs/screenshots/connecte.png) |

| Form validation | Mobile |
|---|---|
| ![Validation](docs/screenshots/validation.png) | <img src="docs/screenshots/mobile.png" alt="Mobile" width="240"> |

## Run it (Windows / Mac / Linux)
```
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser   # asks for username, email, password
python manage.py runserver
```
Open http://127.0.0.1:8000 . SMS codes are **printed in the terminal** in development.
Admin panel: http://127.0.0.1:8000/admin/ — CartheX dashboard: http://127.0.0.1:8000/tableau-de-bord/

### Demo data (admin account included)
```
python manage.py seed_demo --password "Choose-A-Password-1"
```
Creates `admin` (super-administrator), `moderatrice`, `agent.cod`, three verified sellers (`sami`, `leila`, `karim`),
three buyers (`amina`, `youssef`, `nour`), 16 listings with photos, likes, comments, orders at every step and reviews.
All accounts use the password you pass (a random one is printed otherwise). Refuses to run with `DJANGO_DEBUG=0`.

## Tests
```
python manage.py test
```

## PostgreSQL (later)
Set `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` and install `psycopg[binary]`.
Without `POSTGRES_DB` the project uses SQLite.

## Done so far (Week 1, E1 Foundation)
- Custom user: phone (+216, unique), `phone_verified`, role (member / agent / moderator / admin), city
- Register, login, logout, password reset (e-mail printed in terminal in dev)
- SMS code: 6 digits, hashed, 10 min expiry, 5 attempts, 5 sends per hour (RM01)
- Admin panel for users and verification records
- 14 automated tests

## Done (Week 2, E2 seller verification)
- `/vendeurs/devenir-vendeur/`: verified-phone members send display name + ID front/back (JPG, PNG, PDF, 5 MB, content checked, random file names)
- ID files live in `private_media/` (never public). Only the owner and reviewers can open them via `/vendeurs/document/<id>/`; every opening is logged
- `/vendeurs/revue/`: moderators/admins/superusers approve, ask for corrections, or refuse (reason mandatory); nobody can review their own file
- Append-only history of every submission and decision; "Vendeur vérifié" badge and public page only after approval (RM02)
- `python manage.py purge_id_documents` deletes ID files after `ID_DOC_RETENTION_DAYS` (30, to confirm); history stays. Run it daily when deployed
- 39 automated tests at the end of week 2

## Done (security hardening + new interface)
Full attacker-style review, every finding fixed with a regression test (`accounts/tests_security.py`, `sellers/tests_security.py`). **78 tests in total.**

| Attack found | Fix |
|---|---|
| Register a victim's phone number and never verify it: the real owner can never sign up | Only a *verified* number is reserved (partial unique constraint); squatters can't verify a number someone else already verified |
| Scripted sign-ups make CartheX pay for thousands of SMS (SMS pumping) | Caps per account, per phone number, per IP and a global daily budget (`SMS_DAILY_CAP`) |
| Unlimited password guessing, on the site and on `/admin/` | Lock after 5 failures per IP+account (15 min), plus per-IP and per-account caps; enforced in the auth backend, so the admin is covered |
| Parallel requests each get "one more" SMS-code guess | Code check locks the database row |
| Two moderators decide the same file at once; double-click resubmits | Row locks on decisions and submissions |
| Document access log erased when files are purged or replaced | Log keeps a snapshot (owner, side, viewer, IP) and survives; history rows are append-only |
| Files sent back for "corrections" were never purged | Every decision starts the retention clock (`ID_DOC_CORRECTION_DAYS`) |
| ID photos kept GPS position and phone model in EXIF; image files could hide HTML/scripts | Photos are decoded and re-encoded (metadata gone, hidden payloads destroyed, decompression bombs refused); PDFs with JavaScript/launch actions refused; files stored 0600 |
| No CSP, no Permissions-Policy; logged-in pages cached on shared computers | Strict CSP (no inline script or style), Permissions-Policy, CORP/COEP, `no-store` for signed-in pages, sandboxed document viewing |
| Default `dev-only-change-me` secret key silently used in production | App refuses to start with `DJANGO_DEBUG=0` and no strong key, or with `ALLOWED_HOSTS=*` |
| 5 GB upload accepted and spooled to disk | Requests over 12 MB refused (413) before parsing |
| "Amen" vs "amen", "CartheX Officiel", right-to-left override tricks | Case-insensitive usernames, reserved names refused, invisible/bidi characters stripped |
| Reset links valid 3 days; staff sessions as long as members' | Reset links 1 hour; reviewer sessions 8 hours; `__Host-` cookies and HSTS in production |

Also: `/.well-known/security.txt`, security logging, custom error pages, and `python manage.py check --deploy` now flags anything unsafe left for go-live.

## Done (brand identity and interface)
- CartheX logo in the header, footer and browser tab
- Light theme: white surfaces, black text, dark green brand colour, light green highlights; contrast checked (WCAG AA)
- Home page for all of Tunisia, with a 3D crescent and star turning continuously (Three.js, self-hosted)
- Progress bar showing each member's next step; redesigned sign-in, seller and moderator pages; custom error pages
- Mobile-first, keyboard-accessible, reduced motion respected

### Rebuilding the 3D emblem
Only needed if you edit `frontend/emblem3d.js` (the built file is committed):
```
cd frontend
npm install
npm run build      # writes static/js/emblem3d.js
```

### Try it by hand
1. Account A (normal browser): register, verify phone, click "Devenir vendeur", upload two images.
2. Account B = your superuser (private window): log in, open "Revue vendeurs", open the file, approve.
3. Back on account A: home shows "Vendeur vérifié"; public page at /vendeurs/profil/<username>/.

## Done (Week 3, E3 listings)
- `/annonces/publier/`: only **verified sellers** publish. Title, category (9 defaults), condition, price in DT (millimes allowed), governorate, description, 1 to 5 photos
- **One unit per listing**: no quantity. Statuses: en vente → réservé → vendu, or retiré (by the seller) / retiré par la modération
- Photos: JPG/PNG/WebP, 4 MB each, content checked, decoded and **re-encoded to JPEG** (GPS/EXIF removed, hidden payloads destroyed, bombs refused), random names, 640 px thumbnails for cards
- Price and photos are frozen while a buyer holds the item; sellers edit, withdraw and re-list from **Mes annonces**
- Public seller page now shows the seller's listings, average rating and buyer reviews

## Done (Week 4, E4 catalogue + orders)
- **Catalogue** `/annonces/`: search (title, description, category), filters (category, governorate, condition, price range, available only), sort (recent, price, most liked), pagination; only active verified sellers' listings appear
- **Reserve + cash on delivery**: buyer with a verified phone (RM01) reserves the single unit and gives an address; a COD agent calls to confirm; the seller ships; the buyer (or agent) marks it delivered → listing sold. Cancelling puts the item back on sale
- The database guarantees **one open order per listing**; a buyer can hold 5 open orders at most; 10 reservations per day
- The seller only sees the full address **after** the phone confirmation; every step is in an append-only order history
- **Reviews**: after delivery the buyer rates the seller once (1–5 + comment)

## Done (member home, social)
- **Accueil** for signed-in members: progress, search, shortcuts (orders, favourites, listings, sales), orders in progress, categories, new listings, near you (same governorate), most liked, favourites, questions on my listings
- **Likes / favourites** (heart on every card), **comments** under each listing (verified phone required, seller replies marked "Vendeur", 10 per 10 min), **Mon espace** hub, **Mes commandes / Mes ventes**

## Done (admin dashboard) `/tableau-de-bord/`
| Role | Sees |
|---|---|
| Agent COD | overview, COD order queue (call, confirm, deliver, cancel with reason) |
| Moderator | overview, seller files (approve/correct/refuse, as before), listings moderation, comments and reviews moderation |
| Admin / superuser | all of the above + users (search, roles, suspend/reactivate with reason) + journal |

- KPIs (members, verified sellers, listings, open orders, delivered this month and cash collected), 14-day sign-up and order charts
- Only a superuser can create or change an administrator; nobody edits their own account; every action goes to an append-only **journal**
- Hiding a reserved listing cancels the buyer's order automatically
- **124 automated tests** (46 new: permissions per role, order state machine, photo sanitising, search, moderation)

## Before production
Run `python manage.py check --deploy` until it is clean. Set:

| Variable | Why |
|---|---|
| `DJANGO_DEBUG=0` | never show debug pages |
| `DJANGO_SECRET_KEY` | 50+ random characters: `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | your real domain(s) |
| `SMS_BACKEND` | a real SMS provider (the console backend is refused by the deploy check) |
| `REDIS_URL` (+ `pip install redis`) | shared rate-limit counters across workers |
| `DJANGO_ADMIN_URL` | a private admin path instead of `/admin/` |
| `TRUSTED_PROXY_COUNT`, `DJANGO_BEHIND_HTTPS_PROXY=1` | when behind nginx / a load balancer |
| `PRIVATE_MEDIA_ROOT` | ID documents folder, outside the web root |
| `SECURITY_CONTACT` | address shown in `/.well-known/security.txt` |

In nginx also set `client_max_body_size 22m;` (5 listing photos) and serve `MEDIA_ROOT` at `/media/` (only `listings/` lives there; ID documents stay in `PRIVATE_MEDIA_ROOT`). Run `purge_id_documents` daily (cron). Turn on 2-factor login for staff before opening to the public (not built yet).

---

# DevOps mini-project: Docker Compose

Three containers, one command:

| Service | Image | Role | Port |
|---|---|---|---|
| `db` | `postgres:16-alpine` (official) | PostgreSQL, data in volume `pgdata` | internal only |
| `backend` | built from `./Dockerfile` | Django + gunicorn, REST API under `/api/` | 8000 |
| `frontend` | built from `./web/Dockerfile` | nginx serving the SPA, proxies `/api/` to the backend | 8080 |

Networks: `backend-net` (db ↔ backend) and `frontend-net` (frontend ↔ backend). The database is not reachable from the frontend.

## Run (WSL2 / Ubuntu)
```
cp .env.example .env          # then edit the passwords / secret key
docker compose up -d --build
docker compose ps             # all three "healthy"
docker compose logs -f backend
```
Open http://localhost:8080. Demo data (sellers, listings; password of your choice, throwaway database only):
```
docker compose exec backend python manage.py seed_demo --force --password "Choose-A-Password-1"
```
Then sign in on the page as `sami` (verified seller) and create, edit and delete listings.
Stop: `docker compose down` (data kept) or `docker compose down -v` (data erased).

## REST API
| Method | URL | Auth | Purpose |
|---|---|---|---|
| GET | `/api/health/` | none | health check (queries the database) |
| GET | `/api/categories/` | none | categories, cities, conditions |
| GET | `/api/listings/?q=&category=` | none | **R**ead: list public listings |
| GET | `/api/listings/<id>/` | none | **R**ead: one listing |
| POST | `/api/listings/` | Basic, verified seller | **C**reate |
| PUT / PATCH | `/api/listings/<id>/` | Basic, owner | **U**pdate |
| DELETE | `/api/listings/<id>/` | Basic, owner | **D**elete |
| GET | `/api/me/` | Basic | who am I |

```
curl -u sami:PASSWORD -H 'Content-Type: application/json' -X POST localhost:8080/api/listings/ \
  -d '{"title":"Samsung A54","description":"Comme neuf","category":1,"condition":"like_new","price":"900","city":"Gafsa"}'
```
Basic auth is for the demo; serve behind HTTPS in production.

### Request body (POST and PUT: all fields; PATCH: only the changed ones)
| Field | Rule |
|---|---|
| `title` | text, 80 characters max |
| `description` | text, 2000 characters max |
| `category` | category id from `/api/categories/` |
| `condition` | `new`, `like_new`, `good`, `fair` or `parts` |
| `price` | 1 to 500000 DT, 3 decimals max |
| `city` | governorate from `/api/categories/` |

The minimum lengths (title 4, description 15) are checked by the `web/` form only; the API does not enforce them.

`GET /api/listings/` returns `{"results": [...]}` (100 listings max). `category` filters by id.

### Status codes
| Code | Meaning |
|---|---|
| 200 / 201 / 204 | OK / created / deleted |
| 400 | invalid body; per-field messages in `fields` |
| 401 | missing or wrong credentials |
| 403 | account is not a verified seller |
| 404 | listing not found, or not yours |
| 405 | method not allowed |
| 409 | listing not on sale, or it has orders |
| 429 | 20 listings per day reached |


## CI (GitHub Actions)
`.github/workflows/ci.yml`: tests on PostgreSQL, then `docker compose build`, `up --wait` and HTTP checks. On `main`, images are pushed to Docker Hub if the `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` secrets are set.
