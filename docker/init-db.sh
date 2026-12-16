#!/bin/sh
# The official Postgres entrypoint runs this only on a new database volume.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_password SNOC_DB_PASSWORD
CREATE ROLE snoc LOGIN PASSWORD :'app_password';
ALTER DATABASE snoc OWNER TO snoc;
SQL
