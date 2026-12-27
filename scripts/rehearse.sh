#!/usr/bin/env bash
# This script owns only a newly created loopback Compose project.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
unset PYTHONOPTIMIZE PYTHONPATH
export PATH="$PWD/.venv/bin:$PATH"
work=$(mktemp -d)
COMPOSE_PROJECT_NAME=bimketha_drill_$(python -c 'import uuid; print(uuid.uuid4().hex)')
export POSTGRES_HOST=127.0.0.1 POSTGRES_USER=bimketha POSTGRES_DB=bimketha
export POSTGRES_PORT=${DRILL_PORT:-55489}
POSTGRES_PASSWORD=$(python -c 'import secrets; print(secrets.token_hex(32))')
export COMPOSE_PROJECT_NAME POSTGRES_PASSWORD
compose=(docker compose --env-file /dev/null -f compose.yaml -p "$COMPOSE_PROJECT_NAME")
cleanup() {
    "${compose[@]}" down --volumes
    rm -rf -- "$work"
}
trap cleanup EXIT
mkdir "$work/old"
git archive 0f8675e9ba1105b02d7770ce7531178231bac4db | tar -x -C "$work/old"
"${compose[@]}" up -d --wait
db=("${compose[@]}" exec -T db)
sql=("${db[@]}" psql -X -v ON_ERROR_STOP=1 -U bimketha -At)
(cd "$work/old"; alembic upgrade head)
"${sql[@]}" -d bimketha <<'SQL'
INSERT INTO accounts(id,email,name,version,active) VALUES
('00000000-0000-0000-0000-000000000001','drill@example.invalid','Sample',1,true);
INSERT INTO engagement_entries(id,outlet,kind,owner,state,version,details,created)
SELECT gen_random_uuid(),'drill','guide','00000000-0000-0000-0000-000000000001',
CASE WHEN i<=10 THEN 'published' ELSE 'draft' END,1,
jsonb_build_object('title','Guide '||i,'body','Test tea','locale','en'),now()
FROM generate_series(1,1000) i;
SQL
probe() { (cd "$1"; python "$work/probe.py" "$2" "$3"); }
cp scripts/probe.py "$work/probe.py"
probe "$work/old" 0.12.0 smoke
probe "$PWD" 0.13.0 pending
alembic upgrade head
alembic check
probe "$PWD" 0.13.0 load
digest() {
  "${sql[@]}" -d "$1" -c "SELECT to_jsonb(e) FROM engagement_entries e ORDER BY id; SELECT to_jsonb(a) FROM accounts a ORDER BY id; SELECT to_jsonb(c) FROM coupon_campaigns c ORDER BY outlet,code; SELECT version_num FROM alembic_version" | sha256sum
}
baseline=$(digest bimketha)
"${sql[@]}" -d bimketha <<'SQL'
INSERT INTO coupon_campaigns(outlet,code,category,starts,ends,consent,active,minimum,discount)
VALUES ('drill','DRILL','tea',CURRENT_DATE,CURRENT_DATE,true,false,100,10);
SQL
before=$(digest bimketha)
"${db[@]}" pg_dump -U bimketha -Fc -d bimketha > "$work/backup"
(cd "$work"; sha256sum backup > manifest; sha256sum -c manifest)
# A late table conflict must not leave a partial restore.
"${db[@]}" createdb -U bimketha conflict
"${sql[@]}" -d conflict -c "CREATE TABLE workspace_revisions (marker integer)"
if "${db[@]}" pg_restore --exit-on-error --single-transaction -U bimketha -d conflict < "$work/backup" 2>"$work/conflict.log"; then
    echo "Expected restore conflict" >&2
    exit 1
fi
grep -q 'workspace_revisions.*already exists' "$work/conflict.log"
test "$("${sql[@]}" -d conflict -c "SELECT to_regclass('public.accounts') IS NULL")" = t
echo "Conflicting restore rolled back atomically"
"${db[@]}" createdb -U bimketha restored
"${db[@]}" pg_restore --exit-on-error --single-transaction -U bimketha -d restored < "$work/backup"
test "$before" = "$(digest restored)"
(export POSTGRES_DB=restored; alembic check; probe "$PWD" 0.13.0 smoke)
echo "Restored database matches all seeded rows and schema"
alembic downgrade 0015
probe "$work/old" 0.12.0 smoke
alembic upgrade head
test "$baseline" = "$(digest bimketha)"
probe "$PWD" 0.13.0 smoke
echo "Rollout, rollback and re-upgrade verified"
