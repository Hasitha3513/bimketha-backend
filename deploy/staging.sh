#!/usr/bin/env bash
# Local, operator-invoked tooling. Never use a development or production volume.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export STAGE_HOME=${STAGE_HOME:-"$PWD/.staging"}
export STAGE_PORT=${STAGE_PORT:-8443}
export STAGE_ORIGIN=${STAGE_ORIGIN:-https://localhost:$STAGE_PORT}
export STAGE_UID=$(id -u) STAGE_GID=$(id -g)
project=${STAGE_PROJECT:-bimketha_staging}
[[ $project == bimketha_staging || $project =~ ^bimketha_fixture_[a-f0-9]{12}$ ]]
[[ $STAGE_HOME == /* && -d $STAGE_HOME && ! -L $STAGE_HOME && $(stat -c %a "$STAGE_HOME") == 700 ]]
[[ $STAGE_PORT =~ ^[1-9][0-9]{3,4}$ && $STAGE_PORT -le 65535 ]]
[[ $STAGE_ORIGIN =~ ^https://[a-z0-9.-]+(:[0-9]{1,5})?$ ]]
exec 9>"$STAGE_HOME/lock"
flock -n 9 || { echo "Another staging operation is running" >&2; exit 1; }
export RELEASE=${2:-$(cat "$STAGE_HOME/current" 2>/dev/null || echo unconfigured)}
valid_tag() { [[ $1 =~ ^[a-z0-9][a-z0-9_.-]{0,95}$ && $1 != unconfigured && $1 != latest ]]; }
compose() { docker compose --env-file /dev/null -p "$project" -f compose.staging.yaml "$@"; }
smoke() {
    local status
    local -a https=(curl -fsS --max-time 10 --cacert "$STAGE_HOME/cert.pem")
    "${https[@]}" "$STAGE_ORIGIN/health/ready" | grep -q '"status":"ok"' || return 1
    "${https[@]}" "$STAGE_ORIGIN/catalog.html" | grep -q '/assets/catalog-' || return 1
    "${https[@]}" "$STAGE_ORIGIN/api/v1/products?outlet=hq" | grep -q '"items"' || return 1
    status=$(curl -sS --max-time 10 --cacert "$STAGE_HOME/cert.pem" -o /dev/null -w '%{http_code}' "$STAGE_ORIGIN/admin.html") || return 1
    [[ $status == 404 ]]
}
apply_images() {
    compose up -d --wait --wait-timeout 90 mail api web backup && smoke
}
remember() {
    printf '%s\n' "$2" > "$STAGE_HOME/$1.new"
    mv "$STAGE_HOME/$1.new" "$STAGE_HOME/$1"
}
case ${1:-} in
  check)
    compose config -q
    ;;
  status)
    compose ps
    smoke
    ;;
  backup)
    compose run --rm --no-deps backup once
    ;;
  stop)
    compose --profile maintenance down
    ;;
  start|rollback)
    old=$(cat "$STAGE_HOME/current" 2>/dev/null || true)
    if [[ $1 == rollback ]]; then
        RELEASE=$(cat "$STAGE_HOME/previous")
    fi
    valid_tag "$RELEASE" || { echo "Supply an immutable release tag" >&2; exit 1; }
    for service in api web; do
        docker image inspect "bimketha-staging-$service:$RELEASE" >/dev/null
    done
    openssl x509 -in "$STAGE_HOME/cert.pem" -noout -checkend 86400
    compose up -d --wait db
    if [[ -n $old ]]; then
        valid_tag "$old"
        compose run --rm --no-deps backup once
        # Never run a previous image against a newer schema or downgrade data.
        compose run --rm --no-deps migrate alembic current --check-heads
    else
        compose run --rm --no-deps migrate
    fi
    compose run --rm --no-deps migrate alembic check
    compose exec -T db psql -X -v ON_ERROR_STOP=1 -U stage_owner -d bimketha_stage \
      -c 'REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM bimketha_api'
    if ! apply_images; then
        echo "Readiness failed" >&2
        if [[ -n $old && $old != "$RELEASE" ]]; then
            RELEASE=$old
            apply_images || { echo "Rollback requires operator attention" >&2; exit 1; }
        else
            compose stop web api
        fi
        exit 1
    fi
    if [[ -n $old && $old != "$RELEASE" ]]; then remember previous "$old"; fi
    remember current "$RELEASE"
    ;;
  *) echo 'Usage: staging.sh check | start TAG | status | backup | rollback | stop' >&2; exit 2 ;;
esac
