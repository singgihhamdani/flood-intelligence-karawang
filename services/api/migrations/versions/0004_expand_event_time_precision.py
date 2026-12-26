"""Expand flood_events.time_precision check constraint for annual & undated survey records.

Revision ID: 0004_event_time_precision
Revises: 0003_p4_hotspots_exposure
Create Date: 2026-12-24 22:05:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004_event_time_precision"
down_revision: str | Sequence[str] | None = "0003_p4_hotspots_exposure"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE public.flood_events
            DROP CONSTRAINT IF EXISTS ck_flood_events_time_precision_valid;
        ALTER TABLE public.flood_events
            ADD CONSTRAINT ck_flood_events_time_precision_valid CHECK (
                time_precision IN ('exact', 'date', 'month', 'year', 'unknown')
            );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE public.flood_events
        SET time_precision = 'month'
        WHERE time_precision IN ('year', 'unknown');

        ALTER TABLE public.flood_events
            DROP CONSTRAINT IF EXISTS ck_flood_events_time_precision_valid;
        ALTER TABLE public.flood_events
            ADD CONSTRAINT ck_flood_events_time_precision_valid CHECK (
                time_precision IN ('exact', 'date', 'month')
            );
        """
    )
