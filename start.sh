#!/usr/bin/env bash
set -o errexit

cd backend
echo "==> Running database migrations on cloud database..."
python manage.py migrate --noinput

echo "==> Synchronizing dynamic categories, settings & banners..."
python sync_initial_data.py || true

echo "==> Starting Gunicorn production server..."
exec gunicorn config.wsgi:application
