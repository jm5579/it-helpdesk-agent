-- The append-only audit log (design §13). The MCP server can only add rows; reading needs the
-- separate auditor role. Nobody but the owner can change or delete a row.

CREATE TABLE ops.audit_events (
    id                bigserial PRIMARY KEY,
    ts                timestamptz NOT NULL DEFAULT now(),
    request_id        uuid NOT NULL,
    conversation_id   text,
    trace_id          text,
    channel           text NOT NULL CHECK (channel IN ('mcp', 'rest')),
    client_id         text,
    actor_sub         text NOT NULL,
    actor_name        text,
    on_behalf_of_sub  text,
    target_sub        text,
    tool              text NOT NULL,
    args_redacted     jsonb,
    decision          text NOT NULL DEFAULT 'n/a'
                      CHECK (decision IN ('allow', 'confirm', 'approve', 'deny', 'n/a')),
    reason            text,
    pending_action_id uuid,
    approver_sub      text,
    outcome           text NOT NULL CHECK (outcome IN ('received', 'allowed', 'denied', 'pending',
                          'approved', 'rejected', 'executed', 'failed', 'expired')),
    latency_ms        integer
);

CREATE INDEX audit_events_ts ON ops.audit_events (ts);

GRANT USAGE ON SCHEMA ops TO ops_writer, auditor;
GRANT INSERT ON ops.audit_events TO ops_writer;
-- INSERT ... RETURNING id needs SELECT on the returned column, and only that column.
GRANT SELECT (id) ON ops.audit_events TO ops_writer;
GRANT USAGE ON SEQUENCE ops.audit_events_id_seq TO ops_writer;
GRANT SELECT ON ops.audit_events TO auditor;
