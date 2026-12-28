#!/usr/bin/env bash
# Ephemeral integration fixture only. No external host, persistent volume or user dotenv.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
work=$(mktemp -d)
export STAGE_HOME="$work/private"
export STAGE_PORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
export STAGE_ORIGIN="https://localhost:$STAGE_PORT"
export STAGE_PROJECT="bimketha_fixture_$(openssl rand -hex 6)"
export STAGE_UID=$(id -u) STAGE_GID=$(id -g)
export RELEASE=${1:?Pass the test image tag}
compose() { docker compose --env-file /dev/null -p "$STAGE_PROJECT" -f compose.staging.yaml "$@"; }
cleanup() {
    if [[ $? != 0 ]]; then compose ps -a; fi
    compose --profile maintenance down -v -t 2
    for svc in api web; do docker image rm "bimketha-staging-$svc:$STAGE_PROJECT" >/dev/null 2>&1 || true; done
    rm -rf -- "$work"
}
trap cleanup EXIT
deploy/configure.sh "$STAGE_HOME"
if deploy/configure.sh "$STAGE_HOME" 2>/dev/null; then exit 1; fi
if STAGE_ORIGIN=http://localhost deploy/staging.sh check; then exit 1; fi
deploy/staging.sh check
deploy/staging.sh start "$RELEASE"
deploy/staging.sh status
python3 deploy/staging_probe.py
node "${FRONTEND_DIR:-../BIMKETHA-FRONTEND}/scripts/test-staging.mjs"
if compose logs api web mail 2>&1 | grep -E '@example[.]com|One-time code:|__Host-bimketha=' >/dev/null; then
    echo "Private data in logs" >&2
    exit 1
fi
sql() {
    compose exec -T db psql -X -At -v ON_ERROR_STOP=1 -U stage_owner -d "$1" -c "$2"
}
test "$(sql bimketha_stage "SELECT has_table_privilege('bimketha_api','alembic_version','update')")" = f
check_ticket() {
    test "$(sql "$1" "SELECT count(*) FROM operations_items i JOIN outlet_grants g ON i.maker=g.account AND i.outlet=g.outlet WHERE g.role='manager' AND i.outlet='hq' AND i.kind='ticket' AND i.details->>'subject'='Package verification' AND i.details->>'message'='Local test of outlet records'")" = 1
}
check_ticket bimketha_stage
compose exec -T api sh /srv/entrypoint.sh python - --fixture <scripts/db_review.py >"$work/inventory-before.json"
deploy/staging.sh backup
latest=$(find "$STAGE_HOME/backups" -name manifest | sort | tail -1)
(cd "$(dirname "$latest")"; sha256sum -c manifest)
compose exec -T db createdb -U stage_owner restored
compose exec -T db pg_restore --no-owner --no-acl --exit-on-error --single-transaction -U stage_owner -d restored < "$(dirname "$latest")/data.dump"
test "$(sql restored 'SELECT count(*) FROM accounts')" = 1
test "$(sql restored 'SELECT version_num FROM alembic_version')" = "$(sql bimketha_stage 'SELECT version_num FROM alembic_version')"
check_ticket restored
echo "Least privilege and backup restore passed"
# Two tags of the same tested image exercise the release pointer without deploying.
for svc in api web; do
    docker tag "bimketha-staging-$svc:$RELEASE" "bimketha-staging-$svc:$STAGE_PROJECT"
done
deploy/staging.sh start "$STAGE_PROJECT"
test "$(cat "$STAGE_HOME/current")" = "$STAGE_PROJECT"
deploy/staging.sh rollback
test "$(cat "$STAGE_HOME/current")" = "$RELEASE"
test "$(sql bimketha_stage 'SELECT count(*) FROM accounts')" = 1
check_ticket bimketha_stage
compose exec -T api sh /srv/entrypoint.sh python - --fixture <scripts/db_review.py >"$work/inventory-after.json"
cmp "$work/inventory-before.json" "$work/inventory-after.json"
echo "Read-only database inventory and runtime checks match after rollback"
deploy/monitor.sh
echo "Paired image switch and rollback passed"
