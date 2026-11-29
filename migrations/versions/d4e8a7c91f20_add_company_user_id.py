
"""Add a sequential user ID scoped to each company.

Revision ID: d4e8a7c91f20
Revises: c8d5f2a1e6b9
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa


revision = "d4e8a7c91f20"
down_revision = "c8d5f2a1e6b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    columns = {
        column["name"]
        for column in inspector.get_columns("users")
    }

    # Add company_user_id if it does not already exist.
    if "company_user_id" not in columns:
        op.add_column(
            "users",
            sa.Column("company_user_id", sa.Integer(), nullable=True)
        )

    # Assign sequential IDs separately for each company.
    # Preserve any company_user_id values that already exist.
    bind.execute(sa.text("""
        WITH existing_max AS (
            SELECT
                company_id,
                MAX(company_user_id) AS max_id
            FROM users
            GROUP BY company_id
        ),
        numbered_users AS (
            SELECT
                u.id,
                COALESCE(em.max_id, 0) +
                ROW_NUMBER() OVER (
                    PARTITION BY u.company_id
                    ORDER BY u.created_at NULLS FIRST, u.id
                ) AS sequential_id
            FROM users AS u
            LEFT JOIN existing_max AS em
                ON em.company_id = u.company_id
            WHERE u.company_user_id IS NULL
        )
        UPDATE users AS target
        SET company_user_id = numbered_users.sequential_id
        FROM numbered_users
        WHERE target.id = numbered_users.id
    """))

    # Make company_user_id mandatory.
    inspector = sa.inspect(bind)

    columns = {
        column["name"]: column
        for column in inspector.get_columns("users")
    }

    if columns["company_user_id"]["nullable"]:
        op.alter_column(
            "users",
            "company_user_id",
            existing_type=sa.Integer(),
            nullable=False
        )

    # Ensure each company has unique company_user_id values.
    constraints = {
        constraint.get("name")
        for constraint in sa.inspect(bind).get_unique_constraints("users")
    }

    if "uq_users_company_user_id" not in constraints:
        op.create_unique_constraint(
            "uq_users_company_user_id",
            "users",
            ["company_id", "company_user_id"]
        )


def downgrade() -> None:
    # Preserve company user IDs during downgrade.
    pass
