# Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `DJANGO_DEBUG` | `1` | Set `0` in production |
| `DJANGO_SECRET_KEY` | dev value | REQUIRED when DEBUG=0 (app refuses to start otherwise) |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hosts |
| `DJANGO_SSL_REDIRECT` | `1` | Only used when DEBUG=0 |
| `DJANGO_HSTS_SECONDS` | `3600` | Raise to 31536000 once HTTPS is stable |
| `DJANGO_LOG_LEVEL` | `INFO` | Console log level |
| `POSTGRES_DB/USER/PASSWORD/HOST/PORT` | unset (SQLite) | PostgreSQL connection |
| `SMS_BACKEND` | console backend | Dotted path of an SMS backend class |
| `EMAIL_BACKEND` | console | E-mail backend |
| `PRIVATE_MEDIA_ROOT` | `./private_media` | Where ID documents are stored (never public) |

Never commit real values. Generate a key: `python -c "import secrets;print(secrets.token_urlsafe(60))"`.
