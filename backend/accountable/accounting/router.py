"""What the reports to come will read from the books (J10): balances, monthly totals and entries.

It reads only the journal. Whether a record is still there comes from the areas through
main.py, as the cash flow's money does, so this area names no other.
"""

from collections.abc import Sequence
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import Connection, Row, func, select

from accountable import api, db, ledger, months
from accountable.accounting import schemas
from accountable.users import person, users

router = APIRouter(prefix="/accounting")

_entries, _lines = ledger.journal_entries, ledger.journal_lines


def app_sources(request: Request) -> Sequence[ledger.Source]:
    """Every area's records that post to the books, which main.py puts on the app."""
    return request.app.state.sources


AppSources = Annotated[Sequence[ledger.Source], Depends(app_sources)]


def _net(account: ledger.Account, debit: int, credit: int) -> int:
    return debit - credit if account.raised_by_debit else credit - debit


_totals = select(
    _lines.c.account,
    func.sum(_lines.c.debit_cents).label("debit"),
    func.sum(_lines.c.credit_cents).label("credit"),
).join(_entries, _entries.c.id == _lines.c.entry_id)


@router.get("/balances")
def get_balances(today: api.Today, on: date | None = None) -> schemas.Balances:
    """Every account at the end of the day given, or of today."""
    on = on or today
    with db.reading() as conn:
        rows = conn.execute(_totals.where(_entries.c.entry_date <= on).group_by(_lines.c.account)).all()
    # int(), because Postgres sums 64-bit integers as decimals.
    totals = {row.account: (int(row.debit), int(row.credit)) for row in rows}
    return schemas.Balances(
        on=on,
        accounts=[
            schemas.AccountBalance(
                account=account.code,
                name=account.name,
                kind=account.kind,
                balance_cents=_net(account, *totals.get(account.code, (0, 0))),
            )
            for account in ledger.ACCOUNTS
        ],
    )


def _month(key: str, totals: dict[tuple[str, str], tuple[int, int]]) -> schemas.Month:
    accounts = []
    for account in ledger.ACCOUNTS:
        debit, credit = totals.get((key, account.code), (0, 0))
        accounts.append(
            schemas.AccountMonth(
                account=account.code, debit_cents=debit, credit_cents=credit, net_cents=_net(account, debit, credit)
            )
        )
    return schemas.Month(month=key, accounts=accounts)


@router.get("/months")
def get_months() -> schemas.Months:
    """Grouped by account and date in the database, and folded into months here, because
    grouping by month needs date functions that differ between SQLite and Postgres."""
    with db.reading() as conn:
        rows = conn.execute(
            _totals.add_columns(_entries.c.entry_date).group_by(_lines.c.account, _entries.c.entry_date)
        ).all()
    if not rows:
        return schemas.Months(months=[])
    totals: dict[tuple[str, str], tuple[int, int]] = {}
    for row in rows:
        key = (months.month_key(row.entry_date), row.account)
        debit, credit = totals.get(key, (0, 0))
        totals[key] = (debit + int(row.debit), credit + int(row.credit))
    first, last = min(row.entry_date for row in rows), max(row.entry_date for row in rows)
    count = (last.year - first.year) * 12 + last.month - first.month + 1
    return schemas.Months(months=[_month(month.key, totals) for month in months.last_months(last, count)])


def _entry_rows(conn: Connection, account: str | None, since: date | None, until: date | None) -> Sequence[Row]:
    """A row for each line of each entry asked for."""
    query = (
        select(
            _entries,
            _lines.c.account,
            _lines.c.debit_cents,
            _lines.c.credit_cents,
            users.c.name.label("created_by_name"),
            users.c.email.label("created_by_email"),
        )
        .join(_lines, _lines.c.entry_id == _entries.c.id)
        .outerjoin(users, _entries.c.created_by == users.c.id)
        .order_by(_entries.c.entry_date, _entries.c.id, _lines.c.id)
    )
    if account is not None:
        # All the lines of each entry that touches the account.
        query = query.where(_entries.c.id.in_(select(_lines.c.entry_id).where(_lines.c.account == account)))
    if since is not None:
        query = query.where(_entries.c.entry_date >= since)
    if until is not None:
        query = query.where(_entries.c.entry_date <= until)
    return conn.execute(query).all()


def _existing(conn: Connection, sources: Sequence[ledger.Source], rows: Sequence[Row]) -> dict[str, set[int]]:
    """The ids of the records still there, for each source among the rows, with one query each."""
    asked_for = {row.source for row in rows}
    return {source.name: set(conn.scalars(source.ids)) for source in sources if source.name in asked_for}


def _entry(row: Row, existing: dict[str, set[int]]) -> dict[str, Any]:
    return {
        "id": row.id,
        "date": row.entry_date,
        "source": schemas.Source(
            type=row.source,
            id=row.source_id,
            invoice_id=row.invoice_id,
            deleted=row.source_id not in existing[row.source],
        ),
        "kind": row.kind,
        "event": row.event,
        "description": row.description,
        "reverses_id": row.reverses_id,
        "created_by": person(row.created_by, row.created_by_name, row.created_by_email),
        "created_at": row.created_at,
        "lines": [],
    }


@router.get("/entries")
def get_entries(
    sources: AppSources,
    account: schemas.AccountCode | None = None,
    since: date | None = None,
    until: date | None = None,
) -> schemas.Entries:
    """All the entries, or those touching one account, from since to until, both included."""
    with db.reading() as conn:
        rows = _entry_rows(conn, account, since, until)
        existing = _existing(conn, sources, rows)
    entries: dict[int, dict[str, Any]] = {}
    for row in rows:
        entry = entries.get(row.id) or entries.setdefault(row.id, _entry(row, existing))
        entry["lines"].append(
            schemas.EntryLine(account=row.account, debit_cents=row.debit_cents, credit_cents=row.credit_cents)
        )
    return schemas.Entries(entries=[schemas.Entry(**entry) for entry in entries.values()])
