"""Persist explicit ordering constraints on the cart."""
from alembic import op
import sqlalchemy as sa

revision = "f2386ab019cd"
down_revision = "d2f76b235ec4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("carts", sa.Column("policy", sa.JSON(), nullable=False, server_default="{}"))


def downgrade():
    op.drop_column("carts", "policy")
