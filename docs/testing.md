# Testing

```bash
python manage.py test
python manage.py makemigrations --check --dry-run
```
Covered: phone normalization incl. spaces, registration, SMS verification (expiry, attempts, rate limit), accounts without phone, login and reset throttling, seller application, file validation, private download permissions and access log, review decisions (self-review blocked, reason required), history, purge command.
Not covered: PostgreSQL, real SMS provider, browsers/JS, load, production HTTPS.
CI: `.github/workflows/ci.yml` runs check, migration check and tests on every push and pull request.
