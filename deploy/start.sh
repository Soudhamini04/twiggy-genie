#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=backend
export PORT="${PORT:-8000}"
export PUBLIC_BASE_URL="${PUBLIC_BASE_URL:-${RENDER_EXTERNAL_URL:-http://127.0.0.1:${PORT}}}"
export MCP_INTERNAL_URL="http://127.0.0.1:${PORT}/mcp"
# A cloud deploy must not accidentally use ephemeral SQLite or demo mode.
if [[ "${RENDER:-}" == "true" || -n "${RENDER_EXTERNAL_URL:-}" ]]; then
  : "${DATABASE_URL:?Set a private PostgreSQL DATABASE_URL in Render}"
  : "${GENIE_API_KEY:?Set a private Gemini GENIE_API_KEY in Render}"
  if [[ "$DATABASE_URL" != postgresql* && "$DATABASE_URL" != postgres://* ]]; then
    echo "Cloud deployment needs PostgreSQL" >&2
    exit 1
  fi
fi
python -m alembic -c backend/alembic.ini upgrade head
python -m scripts.bootstrap
# In-memory conversation locks require a single app worker.
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1
