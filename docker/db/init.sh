#!/bin/bash
# Runs once, when the local database volume is empty: what Supabase would provide, then the project's own
# migrations, the read-only analytics login and made-up sales data. It only ever touches this container's database.
set -euo pipefail
run() { psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@" > /dev/null; }

run <<'SQL'
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE SCHEMA extensions;
GRANT USAGE ON SCHEMA extensions TO PUBLIC;
-- The migrations register the upload bucket here; the files themselves are kept in the document_files volume.
CREATE SCHEMA storage;
CREATE TABLE storage.buckets (
    id text PRIMARY KEY, name text NOT NULL, public boolean DEFAULT false,
    file_size_limit bigint, allowed_mime_types text[]
);
ALTER DATABASE postgres SET search_path = "$user", public, extensions;
SQL

for file in /local/migrations/*.sql; do
  echo "migration $(basename "$file")"
  run -f "$file"
done
run -f /local/analytics_reader.sql
run -v password="$ANALYTICS_PASSWORD" <<'SQL'
CREATE ROLE commerce_reader LOGIN NOINHERIT PASSWORD :'password';
GRANT commerce_analytics_reader TO commerce_reader WITH INHERIT TRUE;
SQL
run -f /local/sample_data.sql
echo "local database is ready"
