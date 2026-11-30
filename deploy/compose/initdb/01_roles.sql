-- Bootstrap roles for the roster database.
-- Run once by the postgres image entrypoint (development only).
--
-- app_migrator : owns schema, runs Alembic, seeds reference tables.
-- app_runtime  : application login. NOT owner, NOT superuser, no BYPASSRLS.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
    CREATE ROLE app_runtime LOGIN PASSWORD 'change-me-runtime' NOSUPERUSER NOBYPASSRLS NOINHERIT;
  END IF;
END
$$;

GRANT CONNECT ON DATABASE roster TO app_runtime;
GRANT USAGE ON SCHEMA public TO app_runtime;

ALTER DEFAULT PRIVILEGES FOR ROLE app_migrator IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE app_migrator IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO app_runtime;
