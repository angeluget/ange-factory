"""The changes the books' checks are run after, made through the API: every kind in J4 (J9).

test_books_checks.py can't be edited, so how each change is made is here, where a later
change to a request can follow it.
"""

import shutil
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from accountable import cli, db
from conftest import TODAY, using_database
from fastapi.testclient import TestClient


def sample_database(migrated_file: Path, path: Path) -> Path:
    """A database with the sample data, seeded on the tests' today."""
    shutil.copyfile(migrated_file, path)
    with using_database(path), pytest.MonkeyPatch.context() as patch:
        patch.setattr(db, "local_today", lambda: TODAY)
        with db.writing() as conn:
            cli.fill_sample(conn)
    return path


def load(sample: Path, database: Path) -> None:
    db.dispose()
    shutil.copyfile(sample, database)


def _opening_balance_and_invoices(api: TestClient) -> Iterator[str]:
    yield from _opening_balance(api)
    yield from _invoices(api)
    _settings(api, opening_balance_cents=None, opening_balance_on=None)
    yield "clear the opening balance"


def _bills_from_a_supplier(api: TestClient) -> Iterator[str]:
    supplier = _send(api, "post", "/api/organizations", {"name": "Northwind Software"})["id"]
    yield from _bills(api, supplier)


# Each makes its changes in turn on an empty database, saying what each was once it's saved.
# They're apart so that no one test has to make them all.
CHANGES: list[Callable[[TestClient], Iterator[str]]] = [_opening_balance_and_invoices, _bills_from_a_supplier]


def _send(api: TestClient, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    reply = api.request(method, path, json=body)
    assert reply.is_success, (method, path, reply.text)
    return reply.json() if reply.content else None


def _settings(api: TestClient, **values: Any) -> None:
    _send(api, "patch", "/api/settings", values)


def _days_ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def _opening_balance(api: TestClient) -> Iterator[str]:
    _settings(
        api,
        company_name="Plainsong Systems",
        tax_rate="8.875",
        opening_balance_cents=4_000_000,
        opening_balance_on=date(2026, 1, 1).isoformat(),
    )
    yield "set the opening balance"
    _settings(api, opening_balance_cents=-250_000, opening_balance_on=date(2026, 2, 1).isoformat())
    yield "change the opening balance to one below zero"


def _invoices(api: TestClient) -> Iterator[str]:
    organization = _send(api, "post", "/api/organizations", {"name": "Harbor & Pine"})["id"]
    product = _send(api, "post", "/api/products", {"name": "Pro license", "unit_price_cents": 4950})["id"]
    contact = _send(api, "post", "/api/contacts", {"name": "Sam Carter", "organization_id": organization})["id"]
    deal = {"name": "Annual support", "organization_id": organization, "main_contact_id": contact}
    deal |= {"stage": "won", "value": 100}
    deal_id = _send(api, "post", "/api/deals", {**deal, "close_date": _days_ago(0)})["id"]

    def issue() -> dict[str, Any]:
        draft = _send(api, "post", "/api/invoices", {"deal_id": deal_id})["id"]
        return _send(api, "post", f"/api/invoices/{draft}/issue", {"lines": [{"product_id": product}]})

    def pay(invoice: dict[str, Any], cents: int) -> dict[str, Any]:
        payment = {"paid_on": _days_ago(0), "amount_cents": cents, "method": "card"}
        return _send(api, "post", f"/api/invoices/{invoice['id']}/payments", payment)

    invoice = issue()
    yield "issue an invoice"
    pay(invoice, 1_000)
    yield "pay it in part"
    paid = pay(invoice, invoice["total_cents"] - 1_000)
    yield "pay it in full"
    _send(api, "delete", f"/api/invoices/{invoice['id']}/payments/{paid['payments'][0]['id']}")
    yield "delete a payment"
    mistake = issue()
    _send(api, "post", f"/api/invoices/{mistake['id']}/void", {})
    yield "void an invoice"


def _bills(api: TestClient, supplier: int) -> Iterator[str]:
    bill = {"organization_id": supplier, "bill_date": _days_ago(20), "category": "software", "amount_cents": 124_000}
    unpaid = _send(api, "post", "/api/bills", {**bill, "bill_number": "NS-1", "tax_cents": 11_005})["id"]
    yield "add an unpaid bill"
    paid = _send(api, "post", "/api/bills", {**bill, "bill_number": "NS-2", "paid_on": _days_ago(5)})["id"]
    yield "add a paid bill"
    edits = [
        ("edit a bill's amount", {"amount_cents": 99_000}),
        ("edit a bill's category", {"category": "office"}),
        ("edit a bill's date", {"bill_date": _days_ago(30)}),
        ("mark a bill paid", {"paid_on": _days_ago(2)}),
        ("edit a bill's amount while it's paid", {"amount_cents": 50_000}),
        ("edit a bill's paid date", {"paid_on": _days_ago(1)}),
        ("mark a bill unpaid", {"paid_on": None}),
    ]
    for what, body in edits:
        _send(api, "patch", f"/api/bills/{unpaid}", body)
        yield what
    _send(api, "delete", f"/api/bills/{paid}")
    yield "delete a paid bill"
    _send(api, "delete", f"/api/bills/{unpaid}")
    yield "delete an unpaid bill"
    _send(api, "post", "/api/bills", {**bill, "bill_number": "NS-3"})
    yield "add a bill that stays"
