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
git archive f5662ee904f22d3b31b16524ae6f7a082cc03135 | tar -x -C "$work/old"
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
probe "$work/old" 0.18.0 smoke
probe "$PWD" 0.53.0 pending
alembic upgrade head
alembic check
python -m scripts.db_review --plan resource/database-plan.example.json
"${sql[@]}" -d bimketha <<'SQL'
ANALYZE engagement_entries;
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM engagement_entries
WHERE outlet='drill' AND state='published'
AND kind IN ('review','community_recipe','page','guide','recipe','course')
ORDER BY created DESC;
SQL
probe "$PWD" 0.53.0 load
digest() {
  "${sql[@]}" -d "$1" -c "SELECT to_jsonb(e) FROM engagement_entries e ORDER BY id; SELECT to_jsonb(a) FROM accounts a ORDER BY id; SELECT to_jsonb(c) FROM coupon_campaigns c ORDER BY outlet,code; SELECT version_num FROM alembic_version" | sha256sum
}
"${sql[@]}" -d bimketha <<'SQL'
INSERT INTO coupon_campaigns(outlet,code,category,starts,ends,consent,active,minimum,discount)
VALUES ('drill','DRILL','tea',CURRENT_DATE,CURRENT_DATE,true,false,100,10);
SQL
before=$(digest bimketha)
# Exercise the empty-table downgrade on a copy. Preserve the populated source.
"${db[@]}" createdb -U bimketha -T bimketha rollback_copy
"${sql[@]}" -d bimketha <<'SQL'
INSERT INTO workspace_observations(id,outlet,code,provider,event,operation,subject,observed,received,fields)
VALUES (gen_random_uuid(),'drill','UX-15-012','fixture',gen_random_uuid(),gen_random_uuid(),
        'monitor',now(),now(),'{"Availability":"99","Error rate":"1","Queue depth":"2","Latency":"20"}');
SQL
observation_digest() {
    "${sql[@]}" -d "$1" -c "SELECT to_jsonb(t) FROM workspace_observations t ORDER BY id" | sha256sum
}
receipt=$(observation_digest bimketha)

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
test "$receipt" = "$(observation_digest restored)"
test "$("${sql[@]}" -d restored -c "SELECT count(*) FROM workspace_observations")" = 1
if POSTGRES_DB=restored alembic downgrade 0031 >"$work/blocked.log" 2>&1; then
    echo "Unexpected downgrade of populated observation history" >&2
    exit 1
fi
grep -q 'Preserve observation history' "$work/blocked.log"
test "$receipt" = "$(observation_digest restored)"
echo "Restored receipt matches and blocks history loss"
(export POSTGRES_DB=restored; alembic check; probe "$PWD" 0.53.0 smoke)
echo "Restored database matches all seeded rows and schema"
(
export POSTGRES_DB=rollback_copy
alembic downgrade 0021
probe "$work/old" 0.18.0 smoke
alembic upgrade head
test "$before" = "$(digest rollback_copy)"
probe "$PWD" 0.53.0 smoke
)
echo "Rollback and re-upgrade verified on isolated copy"

# The opening snapshot lives only in dedicated databases in this disposable project.
python -m scripts.opening > "$work/expected"
test "$("${sql[@]}" -d bimketha -c "SELECT to_regnamespace('opening_check') IS NULL")" = t
"${db[@]}" createdb -U bimketha opening_seed
POSTGRES_DB=opening_seed python -m scripts.opening --drill seed > "$work/staged"
cmp "$work/expected" "$work/staged"
"${db[@]}" pg_dump -U bimketha -Fc -d opening_seed > "$work/opening"
"${db[@]}" createdb -U bimketha opening_verify
"${db[@]}" pg_restore --exit-on-error --single-transaction -U bimketha -d opening_verify < "$work/opening"
POSTGRES_DB=opening_verify python -m scripts.opening --drill verify > "$work/readback"
cmp "$work/expected" "$work/readback"
opening_digest() {
    "${sql[@]}" -d "$1" -c "SELECT format('SELECT %L, to_jsonb(t) FROM opening_check.%I t ORDER BY to_jsonb(t)',tablename,tablename) FROM pg_tables WHERE schemaname='opening_check' ORDER BY tablename" |
      while IFS= read -r statement; do "${sql[@]}" -d "$1" -c "$statement"; done | sha256sum
}
test "$(opening_digest opening_seed)" = "$(opening_digest opening_verify)"
echo "Opening dry run rolled back, restored rows and controls match"
