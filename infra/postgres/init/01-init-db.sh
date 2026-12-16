#!/usr/bin/env sh
set -eu

: "${POSTGRES_DB:=fip}"
: "${POSTGRES_USER:=postgres}"
: "${FIP_MIGRATOR_PASSWORD:?FIP_MIGRATOR_PASSWORD must be set}"
: "${FIP_APP_PASSWORD:?FIP_APP_PASSWORD must be set}"
: "${FIP_TILER_PASSWORD:?FIP_TILER_PASSWORD must be set}"

TEST_DB="${POSTGRES_DB}_test"

echo "[init-db] Creating roles idempotently..."
psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  -v migrator_pw="$FIP_MIGRATOR_PASSWORD" \
  -v app_pw="$FIP_APP_PASSWORD" \
  -v tiler_pw="$FIP_TILER_PASSWORD" <<'EOSQL'
SELECT set_config('fip.migrator_pw', :'migrator_pw', false);
SELECT set_config('fip.app_pw', :'app_pw', false);
SELECT set_config('fip.tiler_pw', :'tiler_pw', false);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fip_migrator') THEN
        EXECUTE format('CREATE ROLE fip_migrator LOGIN PASSWORD %L', current_setting('fip.migrator_pw'));
    ELSE
        EXECUTE format('ALTER ROLE fip_migrator WITH LOGIN PASSWORD %L', current_setting('fip.migrator_pw'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fip_app') THEN
        EXECUTE format('CREATE ROLE fip_app LOGIN PASSWORD %L', current_setting('fip.app_pw'));
    ELSE
        EXECUTE format('ALTER ROLE fip_app WITH LOGIN PASSWORD %L', current_setting('fip.app_pw'));
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fip_tiler') THEN
        EXECUTE format('CREATE ROLE fip_tiler LOGIN PASSWORD %L', current_setting('fip.tiler_pw'));
    ELSE
        EXECUTE format('ALTER ROLE fip_tiler WITH LOGIN PASSWORD %L', current_setting('fip.tiler_pw'));
    END IF;
END
$$;
EOSQL

echo "[init-db] Ensuring test database '${TEST_DB}' exists..."
DB_EXISTS="$(psql -tAc "SELECT 1 FROM pg_database WHERE datname = '${TEST_DB}'" --username "$POSTGRES_USER" --dbname postgres)"
if [ "$DB_EXISTS" != "1" ]; then
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres -c "CREATE DATABASE \"${TEST_DB}\";"
fi

configure_database() {
    TARGET_DB="$1"
    echo "[init-db] Configuring extensions and privileges on '${TARGET_DB}'..."
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$TARGET_DB" <<EOSQL
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

GRANT CONNECT ON DATABASE "${TARGET_DB}" TO fip_migrator, fip_app, fip_tiler;

GRANT USAGE, CREATE ON SCHEMA public TO fip_migrator;
GRANT USAGE ON SCHEMA public TO fip_app, fip_tiler;

GRANT SELECT ON TABLE public.spatial_ref_sys TO fip_migrator, fip_app, fip_tiler;

ALTER DEFAULT PRIVILEGES FOR ROLE fip_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO fip_app;
ALTER DEFAULT PRIVILEGES FOR ROLE fip_migrator IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO fip_app;
ALTER DEFAULT PRIVILEGES FOR ROLE fip_migrator IN SCHEMA public
    GRANT EXECUTE ON FUNCTIONS TO fip_app;
EOSQL
}

configure_database "$POSTGRES_DB"
configure_database "$TEST_DB"

echo "[init-db] Initialization complete."
