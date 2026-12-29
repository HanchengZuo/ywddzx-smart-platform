"""Independent store photos. Production reclassification is explicitly invoked separately."""
from alembic import op

revision = '20261229_005'
down_revision = '20261229_004'
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE IF NOT EXISTS inspection_store_panoramas (
            id SERIAL PRIMARY KEY,
            station_id INTEGER NOT NULL REFERENCES stations(id),
            inspector_id INTEGER NOT NULL REFERENCES users(id),
            description TEXT NOT NULL CHECK (length(trim(description)) BETWEEN 1 AND 10000),
            photo_path TEXT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS store_panorama_time ON inspection_store_panoramas (created_at DESC, id DESC);
        CREATE INDEX IF NOT EXISTS store_panorama_station ON inspection_store_panoramas (station_id);
        CREATE INDEX IF NOT EXISTS store_panorama_photo ON inspection_store_panoramas (photo_path);
        CREATE TABLE IF NOT EXISTS inspection_store_panorama_sources (
            panorama_id INTEGER PRIMARY KEY REFERENCES inspection_store_panoramas(id),
            source_kind TEXT NOT NULL CHECK (source_kind IN ('highlight','issue')),
            source_id INTEGER NOT NULL,
            original JSONB NOT NULL,
            related JSONB NOT NULL,
            migrated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(source_kind,source_id)
        )
    """)


def downgrade():
    # Never discard original evidence or new registrations on a code rollback.
    pass
