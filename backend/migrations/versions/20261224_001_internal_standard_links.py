"""Allow shared external standards without duplicating a link."""
from alembic import op
import sqlalchemy as sa

revision = '20261224_001'
down_revision = '20261223_001'
branch_labels = None
depends_on = None

TABLE = 'inspection_internal_standard_links'
PAIR = 'uq_internal_external_standard'


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(TABLE):
        return
    constraints = inspector.get_unique_constraints(TABLE)
    if not any(c['name'] == PAIR for c in constraints):
        op.create_unique_constraint(PAIR, TABLE, ['external_standard_id', 'internal_standard_id'])
    for constraint in constraints:
        if constraint['column_names'] == ['external_standard_id']:
            op.drop_constraint(constraint['name'], TABLE, type_='unique')


def downgrade():
    # Refuse to downgrade when shared links exist rather than discard associations.
    op.create_unique_constraint('inspection_internal_standard_links_external_standard_id_key',
                                TABLE, ['external_standard_id'])
    op.drop_constraint(PAIR, TABLE, type_='unique')
