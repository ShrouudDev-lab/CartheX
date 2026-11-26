# Operations

## Purge of ID documents (risk #5)
`python manage.py purge_id_documents --dry-run` lists what would be deleted; without `--dry-run` it deletes files older than `ID_DOC_RETENTION_DAYS` after a decision. The history rows stay. The 30-day value is UNCONFIRMED. Nothing runs it automatically: schedule it daily once deployed.

Linux cron example (03:15 every day), run from the project folder with the venv python:
```
15 3 * * * cd /path/to/carthex && .venv/bin/python manage.py purge_id_documents >> purge.log 2>&1
```
Check `purge.log` weekly. Do not run on a real server before the retention period is decided.

## Production checklist (not complete)
1. `DJANGO_DEBUG=0` and a real `DJANGO_SECRET_KEY`. 2. HTTPS in front. 3. PostgreSQL tested. 4. Shared cache for throttling if several processes. 5. Backups and encryption of `PRIVATE_MEDIA_ROOT`, virus scanning (decision #3 pending). 6. Static files served (decision #11 pending). 7. Real SMS provider. 8. Run `python manage.py check --deploy`.
