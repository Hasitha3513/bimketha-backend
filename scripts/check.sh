#!/usr/bin/env bash
# Only run with a disposable database. This applies all migrations.
set -euo pipefail
ruff check .
ruff format --check .
mypy app tests migrations scripts/probe.py scripts/opening.py scripts/db_review.py scripts/migration_review.py scripts/source_review.py scripts/owner_review.py scripts/business_audit.py scripts/observation_adapter.py deploy/staging_probe.py
alembic upgrade head
alembic upgrade head
alembic current --check-heads
alembic check
pytest -q
