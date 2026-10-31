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

## Next (Week 2): E2 seller verification
Seller profile, ID upload to private storage, admin approve/reject, badge, decision history.

## Before production
Set `DJANGO_DEBUG=0`, a real `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, and choose an SMS provider (`SMS_BACKEND`).
