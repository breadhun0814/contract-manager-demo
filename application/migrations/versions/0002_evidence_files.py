"""Store completion evidence files."""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evidence_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("obligation_id", sa.Integer(), sa.ForeignKey("obligations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("sha", sa.String(64), nullable=False),
        sa.Column("raw", sa.LargeBinary(), nullable=False),
        sa.Column("created", sa.String(40), nullable=False),
    )
    op.create_index("ix_evidence_files_obligation_id", "evidence_files", ["obligation_id"])


def downgrade():
    op.drop_index("ix_evidence_files_obligation_id", table_name="evidence_files")
    op.drop_table("evidence_files")
