"""The replies the reports to come will read (J10), and the messages for the routes' parameters."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

from accountable import api, ledger
from accountable.ledger import AccountCode
from accountable.users import Person

FIELD_MESSAGES = {
    "on": "Choose a date",
    "account": "Choose an account",
    "since": "Choose a date",
    "until": "Choose a date",
}


class AccountBalance(BaseModel):
    account: AccountCode
    name: str
    kind: ledger.Kind
    balance_cents: api.CentsSum
    """Positive on the side that raises the account (J1)."""


class Balances(BaseModel):
    on: date
    accounts: list[AccountBalance]
    """All twelve, in J1's order."""


class AccountMonth(BaseModel):
    account: AccountCode
    debit_cents: api.CentsSum
    credit_cents: api.CentsSum
    net_cents: api.CentsSum
    """Positive on the side that raises the account (J1)."""


class Month(BaseModel):
    month: str
    """Such as "2026-10"."""
    accounts: list[AccountMonth]


class Months(BaseModel):
    months: list[Month]
    """From the first entry's month to the last's, oldest first."""


class Source(BaseModel):
    """The record an entry came from."""

    type: Literal["invoice", "payment", "bill", "opening_balance"]
    id: int
    invoice_id: int | None
    """A payment's invoice."""
    deleted: bool


class EntryLine(BaseModel):
    account: AccountCode
    debit_cents: int
    credit_cents: int


class Entry(BaseModel):
    id: int
    date: date
    source: Source
    kind: Literal["invoice", "payment", "bill", "bill_payment", "opening_balance"]
    event: str
    description: str
    reverses_id: int | None
    created_by: Person | None
    created_at: api.UtcTime
    lines: list[EntryLine]


class Entries(BaseModel):
    entries: list[Entry]
    """By date, then in the order posted."""
