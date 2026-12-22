"""The books' four checks (J9). No later change may edit this file.

Each check reads only what the API replies, so reshaping the code or the tables behind it
needs no edit here. The data and the changes are made in books_changes.py.
"""

from collections.abc import Callable
from typing import Any

import books_changes
import pytest
from fastapi.testclient import TestClient

# The end of the calendar, so a bill dated ahead counts too.
EVER = "9999-12-31"


def read(api: TestClient, path: str) -> Any:
    reply = api.get(path)
    assert reply.status_code == 200, reply.text
    return reply.json()


def entries(api: TestClient) -> list[dict[str, Any]]:
    return read(api, "/api/accounting/entries")["entries"]


def balance(api: TestClient, account: str) -> int:
    accounts = read(api, f"/api/accounting/balances?on={EVER}")["accounts"]
    [found] = [row for row in accounts if row["account"] == account]
    return int(found["balance_cents"])


def every_entry_balances(api: TestClient, after: str) -> None:
    posted = entries(api)
    assert posted, after
    for entry in posted:
        debits = sum(line["debit_cents"] for line in entry["lines"])
        assert debits == sum(line["credit_cents"] for line in entry["lines"]), (after, entry)
        assert len(entry["lines"]) >= 2, (after, entry)


def the_books_balance(api: TestClient, after: str) -> None:
    lines = [line for entry in entries(api) for line in entry["lines"]]
    assert lines, after
    assert sum(line["debit_cents"] for line in lines) == sum(line["credit_cents"] for line in lines), after


def receivable_is_what_invoices_are_owed(api: TestClient, after: str) -> None:
    owed = sum(invoice["owed_cents"] for invoice in read(api, "/api/invoices"))
    assert balance(api, "receivable") == owed, after


def payable_is_the_unpaid_bills(api: TestClient, after: str) -> None:
    unpaid = sum(bill["total_cents"] for bill in read(api, "/api/bills") if bill["paid_on"] is None)
    assert balance(api, "payable") == unpaid, after


CHECKS: list[Callable[[TestClient, str], None]] = [
    every_entry_balances,
    the_books_balance,
    receivable_is_what_invoices_are_owed,
    payable_is_the_unpaid_bills,
]


@pytest.fixture(scope="module")
def sample_file(migrated_file, tmp_path_factory):
    return books_changes.sample_database(migrated_file, tmp_path_factory.mktemp("books") / "books.db")


@pytest.mark.parametrize("check", CHECKS)
def test_on_the_sample_data(api, database, sample_file, check):
    books_changes.load(sample_file, database)
    check(api, "seeding")


@pytest.mark.parametrize("changes", books_changes.CHANGES)
@pytest.mark.parametrize("check", CHECKS)
def test_after_every_kind_of_change(api, check, changes):
    for change in changes(api):
        check(api, change)
