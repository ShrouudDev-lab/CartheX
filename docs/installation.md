# Installation

Keep the project in the Linux home on WSL (`~/dev/carthex`), not under `/mnt/c`.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Open http://127.0.0.1:8000. In development SMS codes and e-mails print in the terminal.
Admin panel: `/admin/` (log in as the superuser).

PostgreSQL: set `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` and install `psycopg[binary]`. Not yet tested.
