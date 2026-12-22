"""The books' journal: the entries and their lines (J1 to J9).

It adds no rows. The books catch up with the records as the backend starts, after the
migrations (J7), so the posting rules are written in one place only. An entry's source_id
and invoice_id aren't foreign keys, because the entry outlives its record. On Postgres,
both tables get row-level security with no policies, like every other.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

_ACCOUNTS = [
    "cash",
    "receivable",
    "payable",
    "tax_payable",
    "owners_equity",
    "revenue",
    "expense_software",
    "expense_contractors",
    "expense_travel",
    "expense_office",
    "expense_marketing",
    "expense_other",
]
_SOURCES = ["invoice", "payment", "bill", "opening_balance"]
_KINDS = ["invoice", "payment", "bill", "bill_payment", "opening_balance"]
_EVENTS = [
    "issued",
    "voided",
    "recorded",
    "deleted",
    "added",
    "changed",
    "marked_paid",
    "marked_unpaid",
    "set",
    "removed",
]


def upgrade() -> None:
    op.create_table(
        "journal_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reverses_id", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(sa.column("source").in_(_SOURCES), name=op.f("ck_journal_entries_source")),
        sa.CheckConstraint(sa.column("kind").in_(_KINDS), name=op.f("ck_journal_entries_kind")),
        sa.CheckConstraint(sa.column("event").in_(_EVENTS), name=op.f("ck_journal_entries_event")),
        sa.ForeignKeyConstraint(
            ["reverses_id"], ["journal_entries.id"], name=op.f("fk_journal_entries_reverses_id_journal_entries")
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name=op.f("fk_journal_entries_created_by_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_entries")),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_journal_entries_entry_date"), "journal_entries", ["entry_date"])
    op.create_index(op.f("ix_journal_entries_created_by"), "journal_entries", ["created_by"])
    op.create_index("ix_journal_entries_source_source_id", "journal_entries", ["source", "source_id"])
    op.create_index("ix_journal_entries_reverses_id", "journal_entries", ["reverses_id"], unique=True)

    debit, credit = sa.column("debit_cents"), sa.column("credit_cents")
    op.create_table(
        "journal_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entry_id", sa.Integer(), nullable=False),
        sa.Column("account", sa.Text(), nullable=False),
        sa.Column("debit_cents", sa.BigInteger(), nullable=False),
        sa.Column("credit_cents", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(sa.column("account").in_(_ACCOUNTS), name=op.f("ck_journal_lines_account")),
        sa.CheckConstraint(
            sa.or_(sa.and_(debit > 0, credit == 0), sa.and_(debit == 0, credit > 0)),
            name=op.f("ck_journal_lines_one_side"),
        ),
        sa.ForeignKeyConstraint(
            ["entry_id"], ["journal_entries.id"], name=op.f("fk_journal_lines_entry_id_journal_entries")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_lines")),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_journal_lines_entry_id"), "journal_lines", ["entry_id"])
    op.create_index(op.f("ix_journal_lines_account"), "journal_lines", ["account"])

    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TABLE journal_entries ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE journal_lines ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("journal_lines")
    op.drop_table("journal_entries")
