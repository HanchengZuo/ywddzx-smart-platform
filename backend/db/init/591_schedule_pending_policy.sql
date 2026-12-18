CREATE TABLE IF NOT EXISTS inspection_schedule_pending_policy (
    id SMALLINT PRIMARY KEY CHECK (id = 1),
    current_cycle_only BOOLEAN NOT NULL DEFAULT TRUE,
    revision INTEGER NOT NULL DEFAULT 0,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMP
);
INSERT INTO inspection_schedule_pending_policy (id) VALUES (1) ON CONFLICT DO NOTHING;
