FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt requirements-processing.txt requirements-browser.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system app \
    && useradd --system --gid app --no-create-home app \
    && chown app:app /app

COPY --chown=app:app manage.py ./
COPY --chown=app:app app/ app/
COPY --chown=app:app config/ config/
COPY --chown=app:app templates/ templates/
COPY --chown=app:app static/ static/

USER app
RUN DJANGO_DEBUG=1 python manage.py collectstatic --noinput

EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 120 --access-logfile - --error-logfile -"]
