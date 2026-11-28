-- The device inventory (Intune-like). A device is visible to its owner and to IT staff.

CREATE TABLE inventory.devices (
    id            text PRIMARY KEY,
    owner_sub     text NOT NULL,
    kind          text NOT NULL CHECK (kind IN ('laptop', 'phone')),
    model         text NOT NULL,
    serial        text NOT NULL,
    os            text NOT NULL,
    compliant     boolean NOT NULL,
    last_check_in timestamptz NOT NULL
);

CREATE INDEX devices_owner ON inventory.devices (owner_sub);

ALTER TABLE inventory.devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory.devices FORCE ROW LEVEL SECURITY;

GRANT USAGE ON SCHEMA inventory TO kb_reader;
GRANT SELECT ON inventory.devices TO kb_reader;

CREATE POLICY devices_visible ON inventory.devices FOR SELECT TO kb_reader
    USING (owner_sub = app.current_sub() OR '/roles/it-staff' = ANY (app.current_groups()));
