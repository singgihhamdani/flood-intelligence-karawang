"""Baseline extensions check and set_updated_at trigger function.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-16 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Extensions are provisioned idempotently by infra/postgres/init/01-init-db.sh
    # as superuser; IF NOT EXISTS also succeeds when already installed.
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.set_updated_at()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$;
        """
    )


def downgrade() -> None:
    # Extensions are owned by database init and shared across schemas; only drop
    # the migration-managed trigger helper function on downgrade.
    op.execute("DROP FUNCTION IF EXISTS public.set_updated_at()")
