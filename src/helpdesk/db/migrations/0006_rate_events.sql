-- Per-employee rate limits for sensitive tools (design §17), e.g. 3 password resets an hour.

CREATE TABLE ops.rate_events (
    sub  text NOT NULL,
    tool text NOT NULL,
    ts   timestamptz NOT NULL
);

CREATE INDEX rate_events_lookup ON ops.rate_events (sub, tool, ts);

GRANT SELECT, INSERT ON ops.rate_events TO ops_writer;
