#!/bin/sh
set -eu
python manage.py check --deploy
python manage.py check_migration_drift
python manage.py check_frontend_freeze
python manage.py migrate --noinput
python manage.py collectstatic --noinput
if [ "${DEMO_SEED:-0}" = "1" ]; then
  python manage.py seed_demo
fi
exec "$@"
