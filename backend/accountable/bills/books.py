"""What bills post to the books (J3, J4): each bill's own entry, and a paid one's as well.

The routes call bill_saved inside their own db.writing(), so a save and its entries are one
transaction (J5). Each of a bill's two slots is judged on its own, so an edit that leaves one
entry's date, accounts and amounts alone posts nothing for it.
"""

from datetime import datetime

from sqlalchemy import Connection, Row, select

from accountable import ledger
from accountable.bills.tables import bills
from accountable.crm.tables import organizations

SOURCES = (ledger.Source("bill", select(bills.c.id)),)


def _slot(bill_id: int, kind: str) -> ledger.Slot:
    return ledger.Slot("bill", bill_id, kind)


def _description(bill: Row) -> str:
    return f"Bill {bill.bill_number} from {bill.supplier_name}"


def _bill_entry(bill: Row) -> ledger.Entry:
    total = bill.amount_cents + bill.tax_cents
    lines = ledger.transfer(f"expense_{bill.category}", "payable", total)
    return ledger.Entry(_slot(bill.id, "bill"), bill.bill_date, lines, _description(bill))


def _paid_entry(bill: Row) -> ledger.Entry | None:
    if bill.paid_on is None:
        return None
    lines = ledger.transfer("payable", "cash", bill.amount_cents + bill.tax_cents)
    return ledger.Entry(_slot(bill.id, "bill_payment"), bill.paid_on, lines, _description(bill))


def _events(was: Row | None, saved: Row | None) -> tuple[str, str]:
    """What happened, for the bill's own entry and for its paid one."""
    if was is None:
        return "added", "added"
    if saved is None:
        return "deleted", "deleted"
    if was.paid_on is None and saved.paid_on is not None:
        return "changed", "marked_paid"
    if was.paid_on is not None and saved.paid_on is None:
        return "changed", "marked_unpaid"
    return "changed", "changed"


def bill_saved(conn: Connection, was: Row | None, saved: Row | None, user: str, now: datetime) -> None:
    """Posts what a save changed, from the bill as it was, None for one just added, and as it
    is, None for one deleted. Both rows carry the supplier's name."""
    either = saved if saved is not None else was
    assert either is not None
    own_event, paid_event = _events(was, saved)
    own = None if saved is None else _bill_entry(saved)
    paid = None if saved is None else _paid_entry(saved)
    ledger.agree(conn, _slot(either.id, "bill"), own, own_event, user, now)
    ledger.agree(conn, _slot(either.id, "bill_payment"), paid, paid_event, user, now)


def wanted(conn: Connection) -> list[ledger.Wanted]:
    """What every bill calls for, for catching up: put down to who added it, and the paid
    entry to who last changed it (J8)."""
    rows = conn.execute(
        select(bills, organizations.c.name.label("supplier_name"))
        .join(organizations, organizations.c.id == bills.c.organization_id)
        .order_by(bills.c.id)
    ).all()
    found = []
    for row in rows:
        found.append(ledger.Wanted(_bill_entry(row), row.created_by))
        if paid := _paid_entry(row):
            found.append(ledger.Wanted(paid, row.updated_by))
    return found
