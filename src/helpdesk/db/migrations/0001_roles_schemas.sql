-- Schemas, least-privilege roles and the helpers RLS policies use.
-- Roles are cluster-wide (shared by every database on the server), so they are created
-- idempotently; everything else in this file is per-database.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE SCHEMA app;
CREATE SCHEMA kb;
CREATE SCHEMA inventory;
CREATE SCHEMA ops;
CREATE SCHEMA slack;

DO $$
DECLARE
    r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['kb_reader', 'ops_writer', 'auditor', 'slack_app'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN', r);
        END IF;
    END LOOP;
    FOREACH r IN ARRAY ARRAY['mcp_server', 'audit_cli', 'slack_bot'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I LOGIN', r);
        END IF;
        EXECUTE format('ALTER ROLE %I LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE', r);
    END LOOP;
END
$$;

GRANT kb_reader, ops_writer TO mcp_server;
GRANT auditor TO audit_cli;
GRANT slack_app TO slack_bot;

GRANT USAGE ON SCHEMA app TO kb_reader, ops_writer, auditor, slack_app;

-- The employee's groups for this transaction, from the verified token. Empty when unset,
-- so every policy below denies by default.
CREATE FUNCTION app.current_groups() RETURNS text[] LANGUAGE sql STABLE AS $$
    SELECT COALESCE(
        (SELECT array_agg(v) FROM jsonb_array_elements_text(
            NULLIF(current_setting('app.groups', true), '')::jsonb) AS t(v)),
        '{}'::text[])
$$;

CREATE FUNCTION app.current_sub() RETURNS text LANGUAGE sql STABLE AS $$
    SELECT NULLIF(current_setting('app.sub', true), '')
$$;
