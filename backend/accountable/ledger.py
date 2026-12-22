"""The books: the fixed chart of accounts, the journal's two tables, and posting to them (J1 to J9).

Each area that moves money says what its records call for, as entries in slots, and agree()
or catch_up() makes the journal match. Nothing here updates or deletes a row: an entry that
no longer matches its record is cancelled by a reversing entry, and the new one posted.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, get_args

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ColumnElement,
    Connection,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Select,
    Table,
    Text,
    and_,
    column,
    insert,
    or_,
    select,
    true,
)

from accountable.db import TABLE_OPTIONS, metadata, utc_now
from accountable.users import users

Kind = Literal["asset", "liability", "equity", "revenue", "expense"]
AccountCode = Literal[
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


@dataclass(frozen=True)
class Account:
    code: AccountCode
    name: str
    kind: Kind

    @property
    def raised_by_debit(self) -> bool:
        """Whether a debit raises its balance, rather than a credit."""
        return self.kind in ("asset", "expense")


# In the order every list shows them. There's one expense account for each bill category (E6).
ACCOUNTS = (
    Account("cash", "Cash", "asset"),
    Account("receivable", "Receivable", "asset"),
    Account("payable", "Payable", "liability"),
    Account("tax_payable", "Tax payable", "liability"),
    Account("owners_equity", "Owner's equity", "equity"),
    Account("revenue", "Revenue", "revenue"),
    Account("expense_software", "Software", "expense"),
    Account("expense_contractors", "Contractors", "expense"),
    Account("expense_travel", "Travel", "expense"),
    Account("expense_office", "Office", "expense"),
    Account("expense_marketing", "Marketing", "expense"),
    Account("expense_other", "Other", "expense"),
)

SOURCES = ("invoice", "payment", "bill", "opening_balance")
KINDS = ("invoice", "payment", "bill", "bill_payment", "opening_balance")
EVENTS = (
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
)

journal_entries = Table(
    "journal_entries",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("entry_date", Date, nullable=False, index=True),
    # The record it came from. Not a foreign key, because the entry outlives its record.
    Column("source", Text, nullable=False),
    Column("source_id", Integer, nullable=False),
    # A payment's invoice, and blank on the rest.
    Column("invoice_id", Integer),
    Column("kind", Text, nullable=False),
    Column("event", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("reverses_id", ForeignKey("journal_entries.id")),
    Column("created_by", ForeignKey(users.c.id), index=True),
    Column("created_at", DateTime, nullable=False, default=utc_now),
    CheckConstraint(column("source").in_(SOURCES), name="source"),
    CheckConstraint(column("kind").in_(KINDS), name="kind"),
    CheckConstraint(column("event").in_(EVENTS), name="event"),
    Index("ix_journal_entries_source_source_id", "source", "source_id"),
    # An entry is reversed once at most.
    Index("ix_journal_entries_reverses_id", "reverses_id", unique=True),
    **TABLE_OPTIONS,
)

journal_lines = Table(
    "journal_lines",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("entry_id", ForeignKey(journal_entries.c.id), nullable=False, index=True),
    Column("account", Text, nullable=False, index=True),
    Column("debit_cents", BigInteger, nullable=False),
    Column("credit_cents", BigInteger, nullable=False),
    Column("created_at", DateTime, nullable=False, default=utc_now),
    CheckConstraint(column("account").in_(get_args(AccountCode)), name="account"),
    CheckConstraint(
        or_(
            and_(column("debit_cents") > 0, column("credit_cents") == 0),
            and_(column("debit_cents") == 0, column("credit_cents") > 0),
        ),
        name="one_side",
    ),
    **TABLE_OPTIONS,
)


@dataclass(frozen=True, order=True)
class Line:
    account: str
    debit_cents: int = 0
    credit_cents: int = 0


def transfer(debit: str, credit: str, cents: int) -> tuple[Line, Line]:
    """The two lines that debit one account and credit another with the same amount."""
    return Line(debit, debit_cents=cents), Line(credit, credit_cents=cents)


@dataclass(frozen=True)
class Slot:
    """The one place in the books a record's entry goes, such as a bill's bill_payment."""

    source: str
    source_id: int
    kind: str


@dataclass(frozen=True)
class Entry:
    """What a record calls for now. A line for nothing is left out, and an entry with no lines is no entry (J2)."""

    slot: Slot
    on: date
    lines: tuple[Line, ...]
    description: str
    invoice_id: int | None = None

    def __post_init__(self) -> None:
        kept = tuple(line for line in self.lines if line.debit_cents or line.credit_cents)
        object.__setattr__(self, "lines", kept)


@dataclass(frozen=True)
class Wanted:
    """An entry a record calls for, for catching up: who it's put down to, and, for a void
    invoice, that it's cancelled too and by whom (J8)."""

    entry: Entry
    by: str | None
    cancelled: bool = False
    cancelled_by: str | None = None


@dataclass(frozen=True)
class Source:
    """A kind of record that posts to the books, such as "bill", and the ids of those there are
    now, so the books can tell which of their entries' records have been deleted (J10)."""

    name: str
    ids: Select


class UnbalancedEntry(ValueError):
    pass


@dataclass(frozen=True)
class _Posting:
    """A row to write, with its lines."""

    entry: Entry
    event: str
    by: str | None
    reverses_id: int | None = None


@dataclass(frozen=True)
class _Posted:
    """An entry in the journal."""

    id: int
    entry: Entry


def agree(conn: Connection, slot: Slot, entry: Entry | None, event: str, by: str | None, at: datetime) -> None:
    """Makes the slot's live entry the one the record calls for, or none (J4). A different date,
    account or amount reverses the live entry and posts the new one. Anything else posts nothing."""
    live = _live(_read(conn, _in_slot(slot))).get(slot)
    wanted = entry if entry is not None and entry.lines else None
    if live is not None and wanted is not None and _same(live.entry, wanted):
        return
    reversals = [_reversal(live, event, by)] if live is not None else []
    _write(conn, reversals, at)
    _write(conn, [_Posting(wanted, event, by)] if wanted is not None else [], at)


def catch_up(conn: Connection, wanted: Iterable[Wanted], at: datetime) -> None:
    """Makes the whole journal match the records (J7). A live entry in a slot nothing wants is
    reversed. It reads the journal once and inserts in bulk, so it takes the same few
    queries whatever the number of records."""
    posted = _read(conn, true())
    live = _live(posted)
    ever_posted = {found.entry.slot for found, _reverses_id in posted}
    wanted = [item for item in wanted if item.entry.lines]
    wanted_slots = {item.entry.slot for item in wanted}

    new: list[_Posting] = []
    reversals: list[_Posting] = []
    cancelling: list[Wanted] = []
    for item in wanted:
        current = live.get(item.entry.slot)
        if item.cancelled:
            if current is not None:
                reversals.append(_reversal(current, "voided", item.cancelled_by))
            elif item.entry.slot not in ever_posted:
                new.append(_Posting(item.entry, _first_event(item.entry.slot), item.by))
                cancelling.append(item)
        elif current is None:
            new.append(_Posting(item.entry, _first_event(item.entry.slot), item.by))
        elif not _same(current.entry, item.entry):
            event = _changed_event(item.entry.slot)
            reversals.append(_reversal(current, event, item.by))
            new.append(_Posting(item.entry, event, item.by))
    reversals += [
        _reversal(found, _gone_event(slot, wanted_slots), None)
        for slot, found in live.items()
        if slot not in wanted_slots
    ]

    # The reversals of old entries go in before the new ones, so the journal reads in order.
    _write(conn, reversals, at)
    new_ids = _write(conn, new, at)
    voided = [
        _reversal(_Posted(new_ids[item.entry.slot], item.entry), "voided", item.cancelled_by) for item in cancelling
    ]
    _write(conn, voided, at)


def _first_event(slot: Slot) -> str:
    return {
        "invoice": "issued",
        "payment": "recorded",
        "bill": "added",
        "bill_payment": "marked_paid",
        "opening_balance": "set",
    }[slot.kind]


def _changed_event(slot: Slot) -> str:
    return "set" if slot.kind == "opening_balance" else "changed"


def _gone_event(slot: Slot, wanted_slots: set[Slot]) -> str:
    """Why an entry nothing wants any more is reversed."""
    if slot.kind == "opening_balance":
        return "removed"
    if slot.kind == "bill_payment" and Slot(slot.source, slot.source_id, "bill") in wanted_slots:
        return "marked_unpaid"
    return "deleted"


def _same(posted: Entry, wanted: Entry) -> bool:
    """Whether the date, accounts and amounts are the same. A description alone changes nothing."""
    return posted.on == wanted.on and sorted(posted.lines) == sorted(wanted.lines)


def _reversal(posted: _Posted, event: str, by: str | None) -> _Posting:
    """The same date, accounts and description, with the sides swapped."""
    old = posted.entry
    swapped = tuple(Line(line.account, line.credit_cents, line.debit_cents) for line in old.lines)
    return _Posting(Entry(old.slot, old.on, swapped, old.description, old.invoice_id), event, by, posted.id)


def _in_slot(slot: Slot) -> ColumnElement[bool]:
    return and_(
        journal_entries.c.source == slot.source,
        journal_entries.c.source_id == slot.source_id,
        journal_entries.c.kind == slot.kind,
    )


def _read(conn: Connection, which: ColumnElement[bool]) -> list[tuple[_Posted, int | None]]:
    """Each of these entries with its lines, and the id of the entry it reverses, if it's a reversal."""
    rows = conn.execute(
        select(journal_entries, journal_lines.c.account, journal_lines.c.debit_cents, journal_lines.c.credit_cents)
        .join(journal_lines, journal_lines.c.entry_id == journal_entries.c.id)
        .where(which)
        .order_by(journal_entries.c.id, journal_lines.c.id)
    ).all()
    lines: dict[int, list[Line]] = {}
    for row in rows:
        lines.setdefault(row.id, []).append(Line(row.account, row.debit_cents, row.credit_cents))
    return [
        (
            _Posted(
                row.id,
                Entry(
                    Slot(row.source, row.source_id, row.kind),
                    row.entry_date,
                    tuple(lines[row.id]),
                    row.description,
                    row.invoice_id,
                ),
            ),
            row.reverses_id,
        )
        for row in {row.id: row for row in rows}.values()
    ]


def _live(posted: Sequence[tuple[_Posted, int | None]]) -> dict[Slot, _Posted]:
    """Each slot's entry that isn't a reversal and hasn't been reversed."""
    reversed_ids = {reverses_id for _found, reverses_id in posted}
    return {
        found.entry.slot: found for found, reverses_id in posted if reverses_id is None and found.id not in reversed_ids
    }


def _write(conn: Connection, postings: Sequence[_Posting], at: datetime) -> dict[Slot, int]:
    """Inserts these entries, at most one for each slot, with their lines, and gives each slot's new id."""
    if not postings:
        return {}
    for posting in postings:
        _refuse_unbalanced(posting.entry)
    rows = conn.execute(
        insert(journal_entries).returning(
            journal_entries.c.id, journal_entries.c.source, journal_entries.c.source_id, journal_entries.c.kind
        ),
        [_entry_values(posting, at) for posting in postings],
    ).all()
    ids = {Slot(row.source, row.source_id, row.kind): row.id for row in rows}
    conn.execute(
        insert(journal_lines),
        [
            {
                "entry_id": ids[posting.entry.slot],
                "account": line.account,
                "debit_cents": line.debit_cents,
                "credit_cents": line.credit_cents,
                "created_at": at,
            }
            for posting in postings
            for line in posting.entry.lines
        ],
    )
    return ids


def _refuse_unbalanced(entry: Entry) -> None:
    debits = sum(line.debit_cents for line in entry.lines)
    if debits != sum(line.credit_cents for line in entry.lines):
        raise UnbalancedEntry(f"The entry for {entry.slot} doesn't balance")


def _entry_values(posting: _Posting, at: datetime) -> dict[str, object]:
    entry = posting.entry
    return {
        "entry_date": entry.on,
        "source": entry.slot.source,
        "source_id": entry.slot.source_id,
        "invoice_id": entry.invoice_id,
        "kind": entry.slot.kind,
        "event": posting.event,
        "description": entry.description,
        "reverses_id": posting.reverses_id,
        "created_by": posting.by,
        "created_at": at,
    }
