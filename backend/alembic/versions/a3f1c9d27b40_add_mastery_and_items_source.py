"""add mastery and items source

Revision ID: a3f1c9d27b40
Revises: 5531f838aea2
Create Date: 2026-12-01 23:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a3f1c9d27b40"
down_revision: str | Sequence[str] | None = "5531f838aea2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mastery",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("p_known", sa.Float(), nullable=False),
        sa.Column("attempts_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_mastery_topic_id_topics"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_mastery_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "topic_id", name=op.f("pk_mastery")),
    )
    op.create_index(op.f("ix_mastery_topic_id"), "mastery", ["topic_id"], unique=False)
    op.add_column(
        "items",
        sa.Column(
            "source", sa.String(length=20), server_default="bank", nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_column("items", "source")
    op.drop_index(op.f("ix_mastery_topic_id"), table_name="mastery")
    op.drop_table("mastery")
