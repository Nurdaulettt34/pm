"""Add optional profile photos."""

from alembic import op
import sqlalchemy as sa

revision = "0017_profile_photo"
down_revision = "0016_languages_routing_sync"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("avatar_data", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("users", "avatar_data")
