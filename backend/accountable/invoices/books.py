"""What invoices and payments post to the books (J3, J4): an issued invoice's entry, reversed
when it's voided, and each payment's, reversed when it's deleted. Drafts have none.

The routes call these inside their own db.writing(), so a save and its entry are one transaction (J5).
"""

from datetime import datetime

from sqlalchemy import Connection, Row, select

from accountable import ledger
from accountable.invoices.tables import DRAFT, VOID, invoices, payments

SOURCES = (
    ledger.Source("invoice", select(invoices.c.id)),
    ledger.Source("payment", select(payments.c.id)),
)

_issued = select(invoices).where(invoices.c.status != DRAFT)
_received = select(payments, invoices.c.number).join(invoices, invoices.c.id == payments.c.invoice_id)


def _invoice_slot(invoice_id: int) -> ledger.Slot:
    return ledger.Slot("invoice", invoice_id, "invoice")


def _payment_slot(payment_id: int) -> ledger.Slot:
    return ledger.Slot("payment", payment_id, "payment")


def _invoice_entry(invoice: Row) -> ledger.Entry:
    lines = (
        ledger.Line("receivable", debit_cents=invoice.total_cents),
        ledger.Line("revenue", credit_cents=invoice.subtotal_cents),
        ledger.Line("tax_payable", credit_cents=invoice.tax_cents),
    )
    return ledger.Entry(_invoice_slot(invoice.id), invoice.issue_date, lines, f"Invoice {invoice.number}")


def _payment_entry(payment: Row) -> ledger.Entry:
    return ledger.Entry(
        _payment_slot(payment.id),
        payment.paid_on,
        ledger.transfer("cash", "receivable", payment.amount_cents),
        f"Payment on {payment.number}",
        payment.invoice_id,
    )


def invoice_issued(conn: Connection, invoice_id: int, user: str, now: datetime) -> None:
    invoice = conn.execute(_issued.where(invoices.c.id == invoice_id)).one()
    ledger.agree(conn, _invoice_slot(invoice_id), _invoice_entry(invoice), "issued", user, now)


def invoice_voided(conn: Connection, invoice_id: int, user: str, now: datetime) -> None:
    ledger.agree(conn, _invoice_slot(invoice_id), None, "voided", user, now)


def payment_recorded(conn: Connection, payment_id: int, user: str, now: datetime) -> None:
    payment = conn.execute(_received.where(payments.c.id == payment_id)).one()
    ledger.agree(conn, _payment_slot(payment_id), _payment_entry(payment), "recorded", user, now)


def payment_deleted(conn: Connection, payment_id: int, user: str, now: datetime) -> None:
    ledger.agree(conn, _payment_slot(payment_id), None, "deleted", user, now)


def wanted(conn: Connection) -> list[ledger.Wanted]:
    """What every issued invoice and payment calls for, for catching up, put down as J8 says."""
    issued = [
        ledger.Wanted(_invoice_entry(row), row.issued_by, cancelled=row.status == VOID, cancelled_by=row.voided_by)
        for row in conn.execute(_issued.order_by(invoices.c.id))
    ]
    received = [
        ledger.Wanted(_payment_entry(row), row.created_by) for row in conn.execute(_received.order_by(payments.c.id))
    ]
    return issued + received
