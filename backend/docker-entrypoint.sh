#!/bin/sh
set -e

# wait for postgres, compose's healthcheck usually covers this but restarts can race
for i in $(seq 1 30); do
    if python -c "
import sys
from sqlalchemy import create_engine, text
from app.config import get_settings
try:
    create_engine(get_settings().database_url).connect().execute(text('select 1'))
except Exception:
    sys.exit(1)
" 2>/dev/null; then
        break
    fi
    echo "waiting for database ($i)..."
    sleep 2
done

alembic upgrade head
exec "$@"
