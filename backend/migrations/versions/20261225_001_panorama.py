"""Independent, content addressed panorama workspace. No business table writes."""

from alembic import op

revision = "20261225_001"
down_revision = "20261224_002"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE panorama_drafts (
      scope text PRIMARY KEY, rev bigint NOT NULL DEFAULT 0, body jsonb NOT NULL
    );
    CREATE TABLE panorama_changes (
      id bigserial PRIMARY KEY, scope text NOT NULL, actor integer NOT NULL,
      reason text NOT NULL, before_data jsonb NOT NULL, after_data jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX panorama_audit ON panorama_changes(scope,id DESC);
    CREATE TABLE panorama_runs (
      id bigserial PRIMARY KEY, scope text NOT NULL, months text[] NOT NULL, signature text NOT NULL,
      actor integer NOT NULL, state text NOT NULL, inputs jsonb NOT NULL,
      result jsonb, progress jsonb NOT NULL DEFAULT '{}',
      created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE UNIQUE INDEX panorama_running ON panorama_runs(scope,signature) WHERE state='running';
    CREATE INDEX panorama_versions ON panorama_runs(scope,months,id DESC);
    CREATE TABLE panorama_cache (
      scope text NOT NULL, stage text NOT NULL, fingerprint text NOT NULL,
      origin bigint NOT NULL REFERENCES panorama_runs(id), data jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(scope, stage, fingerprint)
    );
    CREATE TABLE panorama_months (
      scope text NOT NULL, month text NOT NULL, fingerprint text NOT NULL,
      origin bigint NOT NULL REFERENCES panorama_runs(id), manifest jsonb NOT NULL, evidence jsonb NOT NULL,
      PRIMARY KEY(scope,month,fingerprint)
    );
    CREATE INDEX panorama_recent ON panorama_months(scope,month,origin DESC);
    CREATE TABLE panorama_calls (
      id bigserial PRIMARY KEY, scope text NOT NULL, fingerprint text NOT NULL,
      origin bigint NOT NULL REFERENCES panorama_runs(id), item text NOT NULL,
      state text NOT NULL, details jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE UNIQUE INDEX panorama_call_claim ON panorama_calls(scope,fingerprint) WHERE state='calling';
    CREATE INDEX panorama_call_run ON panorama_calls(origin,id);
    """)


def downgrade():
    op.execute(
        "DROP TABLE panorama_calls, panorama_months, panorama_cache, panorama_runs, panorama_changes, panorama_drafts"
    )
