
"""add multi-company tenancy and company-specific employee codes

Revision ID: 9a71c2e5b4d8
Revises: 4c8fd8b7f5fb
"""

from alembic import op
import sqlalchemy as sa

revision = "9a71c2e5b4d8"
down_revision = "4c8fd8b7f5fb"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # Confirm the required existing tables.
    tables = set(inspector.get_table_names())
    required = {"companies", "users", "projects"}

    missing = required - tables
    if missing:
        raise RuntimeError(
            f"Required tables are missing: {sorted(missing)}"
        )

    # Check data before making company_id NOT NULL.
    user_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM users")
    ).scalar_one()

    project_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM projects")
    ).scalar_one()

    if user_count or project_count:
        raise RuntimeError(
            "Users or projects already contain records. "
            "Company mapping is required before this migration."
        )

    # Match the existing Neon companies columns to the application model.
    company_columns = {
        c["name"] for c in inspector.get_columns("companies")
    }

    if "company_name" not in company_columns and "name" in company_columns:
        op.alter_column(
            "companies",
            "name",
            new_column_name="company_name",
        )

    if "company_code" not in company_columns and "code" in company_columns:
        op.alter_column(
            "companies",
            "code",
            new_column_name="company_code",
        )

    # Add missing tenancy columns.
    user_columns = {
        c["name"] for c in sa.inspect(bind).get_columns("users")
    }

    if "company_id" not in user_columns:
        op.add_column(
            "users",
            sa.Column("company_id", sa.Integer(), nullable=True),
        )

    if "employee_code" not in user_columns:
        op.add_column(
            "users",
            sa.Column("employee_code", sa.String(80), nullable=True),
        )

    project_columns = {
        c["name"] for c in sa.inspect(bind).get_columns("projects")
    }

    if "company_id" not in project_columns:
        op.add_column(
            "projects",
            sa.Column("company_id", sa.Integer(), nullable=True),
        )

    # Existing users and projects are empty, so NOT NULL is safe here.
    op.alter_column("users", "company_id", nullable=False)
    op.alter_column("users", "employee_code", nullable=False)
    op.alter_column("projects", "company_id", nullable=False)

    # Add foreign keys only when equivalent foreign keys are absent.
    for table_name in ("users", "projects"):
        fks = sa.inspect(bind).get_foreign_keys(table_name)

        has_company_fk = any(
            fk.get("constrained_columns") == ["company_id"]
            and fk.get("referred_table") == "companies"
            and fk.get("referred_columns") == ["id"]
            for fk in fks
        )

        if not has_company_fk:
            op.create_foreign_key(
                f"fk_{table_name}_company_id_companies",
                table_name,
                "companies",
                ["company_id"],
                ["id"],
                ondelete="CASCADE",
            )

    # Add indexes only when missing.
    for table_name in ("users", "projects"):
        indexes = sa.inspect(bind).get_indexes(table_name)
        has_index = any(
            index.get("column_names") == ["company_id"]
            for index in indexes
        )

        if not has_index:
            op.create_index(
                f"ix_{table_name}_company_id",
                table_name,
                ["company_id"],
            )

    # Enforce employee-code uniqueness within each company.
    constraints = sa.inspect(bind).get_unique_constraints("users")

    has_employee_constraint = any(
        constraint.get("column_names")
        == ["company_id", "employee_code"]
        for constraint in constraints
    )

    if not has_employee_constraint:
        op.create_unique_constraint(
            "uq_users_company_employee_code",
            "users",
            ["company_id", "employee_code"],
        )


def downgrade() -> None:
    # Intentionally preserve company data and tenancy columns.
    # Do not remove production data during downgrade.
    pass
