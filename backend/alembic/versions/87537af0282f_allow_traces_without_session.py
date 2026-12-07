"""allow traces without session

Revision ID: 87537af0282f
Revises: a3f1c9d27b40
Create Date: 2026-12-07 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "87537af0282f"
down_revision: str | Sequence[str] | None = "a3f1c9d27b40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "agent_traces", "session_id", existing_type=sa.Integer(), nullable=True
    )


def downgrade() -> None:
    # Traces without a session can't stay once the column is required again.
    op.execute("DELETE FROM agent_traces WHERE session_id IS NULL")
    op.alter_column(
        "agent_traces", "session_id", existing_type=sa.Integer(), nullable=False
    )
