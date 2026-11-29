# ---- Backend: Django REST API served by gunicorn ----
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Collect static files at build time (a throwaway key; the real one is injected at run time).
RUN DJANGO_DEBUG=1 python manage.py collectstatic --noinput

# Run as an unprivileged user; media folders must be writable by it.
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data/media /data/private_media \
    && chown -R app:app /data /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/', timeout=3).status==200 else 1)" || exit 1

CMD ["sh", "docker/entrypoint.sh"]
