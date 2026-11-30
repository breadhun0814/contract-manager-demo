"""Initial schema."""
from alembic import op
from store import access, contracts, jobs, metadata, obligations, sessions, users, versions

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None
TABLES = [users, sessions, contracts, access, versions, obligations, jobs]

def upgrade():
    metadata.create_all(bind=op.get_bind(), tables=TABLES)

def downgrade():
    metadata.drop_all(bind=op.get_bind(), tables=TABLES)

