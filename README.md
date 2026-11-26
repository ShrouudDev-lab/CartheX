# CartheX — MVP (Django)

Marketplace tunisienne de confiance. Pilot: Gafsa. Plan: see the "MVP Backlog and 12-Week Plan" doc.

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
Admin panel: http://127.0.0.1:8000/admin/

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
- 37 automated tests in total

### Try it by hand
1. Account A (normal browser): register, verify phone, click "Devenir vendeur", upload two images.
2. Account B = your superuser (private window): log in, open "Revue vendeurs", open the file, approve.
3. Back on account A: home shows "Vendeur vérifié"; public page at /vendeurs/profil/<username>/.

## Next (Week 3): E3 listings
Listings with photos, category, condition, price, one unit; only verified sellers can publish.

## Before production
Set `DJANGO_DEBUG=0`, a real `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, and choose an SMS provider (`SMS_BACKEND`).
