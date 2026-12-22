"""What the opening balance posts to the books (J3, J4). No other setting posts anything."""

from datetime import datetime

from sqlalchemy import Connection, Row, select

from accountable import ledger
from accountable.company.tables import company_settings

# The settings' one row stands for the opening balance, while it has one.
SOURCES = (
    ledger.Source(
        "opening_balance", select(company_settings.c.id).where(company_settings.c.opening_balance_cents.is_not(None))
    ),
)

_SLOT = ledger.Slot("opening_balance", 1, "opening_balance")


def _entry(settings: Row) -> ledger.Entry | None:
    """Below zero, for an overdrawn account, the sides are the other way round (J3)."""
    cents = settings.opening_balance_cents
    if cents is None:
        return None
    debit, credit = ("cash", "owners_equity") if cents > 0 else ("owners_equity", "cash")
    lines = ledger.transfer(debit, credit, abs(cents))
    return ledger.Entry(_SLOT, settings.opening_balance_on, lines, "Opening balance")


def _settings(conn: Connection) -> Row:
    return conn.execute(select(company_settings).where(company_settings.c.id == 1)).one()


def opening_balance_saved(conn: Connection, user: str, now: datetime) -> None:
    entry = _entry(_settings(conn))
    ledger.agree(conn, _SLOT, entry, "removed" if entry is None else "set", user, now)


def wanted(conn: Connection) -> list[ledger.Wanted]:
    settings = _settings(conn)
    entry = _entry(settings)
    return [] if entry is None else [ledger.Wanted(entry, settings.updated_by)]
