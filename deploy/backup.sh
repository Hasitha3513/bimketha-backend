#!/bin/sh
set -eu
umask 077
export PGPASSWORD="$(cat /run/secrets/runtime)"
while :; do
    stamp=$(date -u +%Y%m%dT%H%M%SZ)
    cd /backups
    temp=$(mktemp -d .partial.XXXXXX)
    trap 'rm -rf "$temp"' EXIT
    pg_dump -Fc --no-owner --no-acl --file="$temp/data.dump"
    pg_restore --list "$temp/data.dump" >/dev/null
    (cd "$temp" && sha256sum data.dump > manifest)
    mv "$temp" "$stamp-${temp#.partial.}"
    trap - EXIT
    echo "Backup verified $stamp"
    find . -mindepth 1 -maxdepth 1 -type d -name '20??????T??????Z-*' -mtime +14 -exec rm -rf '{}' ';'
    test "${1:-}" != once || exit 0
    sleep 86400
done
