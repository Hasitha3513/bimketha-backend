# P01 foundation

Use Python 3.14, uv 0.14.0 and Docker Compose v2 or newer. Run commands from the backend root. On the original development machine use `export PATH="$PWD/.tools:$PATH"` for the local uv binary and `export DOCKER_CONTEXT=default` for the running Docker Engine.

## Local development

```bash
uv sync --locked
if [ ! -e .env ]; then
  (umask 077 && printf 'POSTGRES_PASSWORD=%s\nPOSTGRES_PORT=55432\n' "$(openssl rand -hex 24)" > .env)
fi
docker compose up -d --wait
uv run --locked alembic upgrade head
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs for Swagger UI. GET /health/live checks the process. GET /health/ready expects the database at the current migration head. Both return HTTP 200 with status ok when healthy. An unreachable database or pending revision gives HTTP 503 on readiness. Errors carry a request ID matching X-Request-ID.

Compose binds PostgreSQL to loopback. Keep the generated password with the volume. Changing .env alone cannot reset existing database credentials. Stop with Ctrl+C and `docker compose down` to preserve data. Never commit .env.

## Verification

Use a fresh shell with no external database overrides. The checks apply migrations. Use a unique disposable Compose project and a free port.

```bash
export POSTGRES_PORT=55482
export COMPOSE_PROJECT_NAME="bimketha_test_$$"
docker compose up -d --wait
uv run --locked bash scripts/check.sh
docker compose down --volumes
unset POSTGRES_PORT COMPOSE_PROJECT_NAME
```

The last Compose command deletes that test project's data. Never use it against a shared database. CI uses its own ephemeral PostgreSQL service.

Revision 0001 establishes Alembic tracking with no business tables. On a disposable database verify rollback with `uv run alembic downgrade base`, then upgrade to head again. Import future mapped models into migration metadata before autogeneration. Review both directions before applying migrations. For shared data use a verified backup and a reviewed recovery plan.

The checks cover Ruff, strict mypy, repeated upgrades, migration drift and the original eight foundation pytest cases covering readiness, outage, stale schema, 404, 405, 422, 500 and the [OpenAPI snapshot](openapi.json). Review contract changes before regenerating it with the following command.

```bash
uv run python -c 'import json; from app.main import create_app; print(json.dumps(create_app().openapi(),indent=2,sort_keys=True))' > resource/openapi.json
```

P01 has no customer or admin screen, UX or INT completion, or commercial decision changes. The first storefront integration follows identity and catalog work in P02–P03.
