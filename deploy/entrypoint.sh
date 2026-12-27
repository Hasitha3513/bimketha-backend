#!/bin/sh
set -eu
test "$DEPLOYMENT" = staging
POSTGRES_PASSWORD=$(cat /run/secrets/db_password)
export POSTGRES_PASSWORD
exec "$@"
