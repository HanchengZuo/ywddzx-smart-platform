CREATE TABLE IF NOT EXISTS inspection_schedule_lock_policy (
    id SMALLINT PRIMARY KEY CHECK (id = 1),
    exempt_table_ids INTEGER[] NOT NULL DEFAULT '{}',
    revision INTEGER NOT NULL DEFAULT 0,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMP
);
INSERT INTO inspection_schedule_lock_policy (id) VALUES (1) ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS inspection_schedule_lock_events (
    id BIGSERIAL PRIMARY KEY,
    before_ids INTEGER[] NOT NULL,
    after_ids INTEGER[] NOT NULL,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_name TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
