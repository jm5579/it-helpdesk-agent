-- Pending actions: confirmations and approvals that must happen before a tool call runs
-- (design §9). The MCP server keeps only a hash of each single-use nonce; the raw nonce goes to
-- the outbox, which only the Slack app can read, so it can put it in the Approve button.

CREATE TABLE ops.pending_actions (
    id            uuid PRIMARY KEY,
    tool          text NOT NULL,
    args          jsonb NOT NULL,
    args_hash     text NOT NULL,
    requester_sub text NOT NULL,
    status        text NOT NULL CHECK (status IN ('pending', 'approved', 'denied', 'expired',
                      'cancelled', 'executed', 'failed')),
    nonce_hash    text NOT NULL,
    created_at    timestamptz NOT NULL,
    expires_at    timestamptz NOT NULL,
    executed_at   timestamptz,
    result        jsonb
);

CREATE INDEX pending_actions_open ON ops.pending_actions (expires_at) WHERE status = 'pending';

CREATE TABLE ops.pending_approvals (
    action_id    uuid NOT NULL REFERENCES ops.pending_actions (id) ON DELETE CASCADE,
    step         integer NOT NULL,
    kind         text NOT NULL CHECK (kind IN ('self', 'manager', 'it')),
    approver_sub text,
    decided_by   text,
    decided_at   timestamptz,
    approved     boolean,
    PRIMARY KEY (action_id, step)
);

CREATE TABLE ops.outbox (
    id           bigserial PRIMARY KEY,
    kind         text NOT NULL,
    payload      jsonb NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    delivered_at timestamptz
);

GRANT SELECT, INSERT, UPDATE ON ops.pending_actions, ops.pending_approvals TO ops_writer;
-- The MCP server can add to the outbox but never read it back (it holds raw nonces).
GRANT INSERT ON ops.outbox TO ops_writer;
GRANT USAGE ON SEQUENCE ops.outbox_id_seq TO ops_writer;
GRANT USAGE ON SCHEMA ops TO slack_app;
GRANT SELECT, UPDATE (delivered_at) ON ops.outbox TO slack_app;
