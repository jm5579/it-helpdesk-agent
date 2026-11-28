-- An approved action is claimed (status 'executing') before anything runs, so two runners can
-- never both execute it, and a run that dies midway can be found and marked failed.

ALTER TABLE ops.pending_actions DROP CONSTRAINT pending_actions_status_check;
ALTER TABLE ops.pending_actions ADD CONSTRAINT pending_actions_status_check
    CHECK (status IN ('pending', 'approved', 'executing', 'denied', 'expired', 'cancelled',
                      'executed', 'failed'));
ALTER TABLE ops.pending_actions ADD COLUMN claimed_at timestamptz;
