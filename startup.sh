#!/usr/bin/env bash
# Azure App Service (Linux, Python 3.13) Startup Command
#
# Startup Command 필드에 넣을 값:
#   bash startup.sh
#
# 환경변수 DJANGO_SETTINGS_MODULE=backend.settings.prod 를 앱 설정에서 지정한다.

set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec gunicorn backend.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 2 \
    --timeout 120 \
    --access-logfile - \
    --error-logfile -
