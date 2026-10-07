#!/bin/sh
set -e
python manage.py migrate --noinput
# ONE worker: the live day lives in process memory.
exec uvicorn config.asgi:application --host 0.0.0.0 --port 8080 --workers 1 --no-access-log
