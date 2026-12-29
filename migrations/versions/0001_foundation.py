"""Grant only schema version visibility to the API."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("GRANT SELECT ON public.alembic_version TO runtime")


def downgrade() -> None:
    op.execute("REVOKE SELECT ON public.alembic_version FROM runtime")
