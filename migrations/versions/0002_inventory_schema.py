"""Establish identities, inventory counters and reservation state."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.create_table(
        "principal",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("token_digest", sa.LargeBinary(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("role IN ('OPERATOR', 'BUYER')", name="ck_principal_role"),
        sa.CheckConstraint(
            "octet_length(token_digest) = 32", name="ck_principal_digest_length"
        ),
        sa.UniqueConstraint("token_digest", name="uq_principal_token_digest"),
    )
    op.create_table(
        "inventory",
        sa.Column("sku", sa.Text(collation="C"), primary_key=True),
        sa.Column("total_received", sa.BigInteger(), nullable=False),
        sa.Column("available", sa.BigInteger(), nullable=False),
        sa.Column("held", sa.BigInteger(), nullable=False),
        sa.Column("confirmed", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("sku ~ '^[A-Z0-9-]{1,64}$'", name="ck_inventory_sku"),
        *[
            sa.CheckConstraint(
                f"{column} BETWEEN 0 AND 1000000000000000",
                name=f"ck_inventory_{column}_bounds",
            )
            for column in ("total_received", "available", "held", "confirmed")
        ],
        sa.CheckConstraint(
            "total_received::numeric = available::numeric + held::numeric + confirmed::numeric",
            name="ck_inventory_conservation",
        ),
    )
    op.create_table(
        "reservation",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "sku",
            sa.Text(collation="C"),
            sa.ForeignKey("inventory.sku", ondelete="RESTRICT", onupdate="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "buyer_id",
            sa.Uuid(),
            sa.ForeignKey("principal.id", ondelete="RESTRICT", onupdate="RESTRICT"),
            nullable=False,
        ),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalized_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "quantity BETWEEN 1 AND 1000000000", name="ck_reservation_quantity"
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'CONFIRMED', 'CANCELLED', 'EXPIRED')",
            name="ck_reservation_status",
        ),
        sa.CheckConstraint("expires_at > created_at", name="ck_reservation_expiry"),
        sa.CheckConstraint(
            "(status = 'PENDING' AND finalized_at IS NULL) OR "
            "(status <> 'PENDING' AND finalized_at IS NOT NULL)",
            name="ck_reservation_finalization",
        ),
        sa.CheckConstraint(
            "finalized_at IS NULL OR finalized_at >= created_at",
            name="ck_reservation_finalized_order",
        ),
        sa.CheckConstraint(
            "isfinite(created_at) AND isfinite(expires_at) AND "
            "(finalized_at IS NULL OR isfinite(finalized_at))",
            name="ck_reservation_finite_timestamps",
        ),
    )
    op.create_index("ix_reservation_sku_status", "reservation", ["sku", "status"])
    op.create_index("ix_reservation_buyer_id_id", "reservation", ["buyer_id", "id"])
    op.create_index(
        "ix_reservation_pending_expiry",
        "reservation",
        ["expires_at", "id"],
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    for table, columns in (
        ("principal", ("id",)),
        ("inventory", ("sku",)),
        (
            "reservation",
            ("id", "sku", "buyer_id", "quantity", "created_at", "expires_at"),
        ),
    ):
        changed = " OR ".join(
            f"NEW.{column} IS DISTINCT FROM OLD.{column}" for column in columns
        )
        op.execute(f"""
            CREATE FUNCTION public.guard_{table}_identity() RETURNS trigger
            LANGUAGE plpgsql AS $guard$
            BEGIN
                IF {changed} THEN
                    RAISE EXCEPTION '{table} identity fields are immutable'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_{table}_immutable_identity';
                END IF;
                RETURN NEW;
            END;
            $guard$
        """)
        op.execute(
            f"REVOKE ALL ON FUNCTION public.guard_{table}_identity() FROM PUBLIC"
        )
        op.execute(f"""
            CREATE TRIGGER guard_{table}_identity BEFORE UPDATE ON public.{table}
            FOR EACH ROW EXECUTE FUNCTION public.guard_{table}_identity()
        """)
    op.execute("GRANT SELECT ON public.principal TO runtime")
    op.execute(
        "GRANT SELECT, INSERT ON public.inventory, public.reservation TO runtime"
    )
    op.execute(
        "GRANT UPDATE (total_received, available, held, confirmed) ON public.inventory TO runtime"
    )
    op.execute("GRANT UPDATE (status, finalized_at) ON public.reservation TO runtime")


def downgrade() -> None:
    for table in ("reservation", "inventory", "principal"):
        op.drop_table(table)
        op.execute(f"DROP FUNCTION public.guard_{table}_identity()")
