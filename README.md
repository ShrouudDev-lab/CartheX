# CartheX

A trusted online marketplace for Tunisia, built with Django. Sellers are identity-verified before their listings can be sold; buyers verify their phone number.

**Status:** early development. Implemented: accounts and phone verification, seller identity verification. Not yet implemented: listings, cart, orders, payments, delivery.

## Stack
Python 3 · Django 5.2 · SQLite (development) / PostgreSQL (production, not yet tested) · server-rendered templates.

## Quick start
```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Open http://127.0.0.1:8000. In development, SMS codes and e-mails are printed in the terminal.

## Tests
```bash
python manage.py test
```
Continuous integration runs the checks and the test suite on every push (`.github/workflows/ci.yml`).

## Documentation
See [`docs/`](docs/README.md): architecture, database schema, permissions, business rules, installation, testing, environment variables and operations.

## Security notes
Identity documents are stored outside any public folder and served only to their owner and to reviewers; every access is logged. Never commit `.env` files, databases or `private_media/`.
