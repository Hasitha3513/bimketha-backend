#!/bin/sh
set -eu
# Invoked only by postgres on an empty staging volume.
export APP_PASSWORD="$(cat /run/secrets/runtime)"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -X -v ON_ERROR_STOP=1 <<'SQL'
\getenv password APP_PASSWORD
CREATE ROLE bimketha_api LOGIN PASSWORD :'password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO bimketha_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO bimketha_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO bimketha_api;
SQL
