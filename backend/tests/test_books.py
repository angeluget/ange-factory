"""The books (J1 to J11): each entry, each reversal, catching up and what the reports will read."""

from datetime import date
from typing import Any

import pytest
from accountable import cli, db, ledger, users
from accountable.bills.tables import CATEGORIES, bills
from accountable.company.tables import company_settings
from accountable.invoices.tables import payments
from conftest import LOCAL, NOW, TODAY
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, select, update

# The chart and agreeing one slot, tested on the ledger itself.

SLOT = ledger.Slot("bill", 7, "bill")


def entry(cents: int = 12_000, on: date = TODAY, account: str = "expense_software", description: str = "Bill 7"):
    return ledger.Entry(SLOT, on, ledger.transfer(account, "payable", cents), description)


def agree(wanted: ledger.Entry | None, event: str = "changed") -> None:
    with db.writing() as conn:
        ledger.agree(conn, SLOT, wanted, event, None, NOW)


def journal() -> list[tuple]:
    """Each entry as (date, event, what it reverses, its lines), in the order posted."""
    entries, lines = ledger.journal_entries, ledger.journal_lines
    with db.reading() as conn:
        rows = conn.execute(select(entries).order_by(entries.c.id)).all()
        found = conn.execute(select(lines).order_by(lines.c.id)).all()
    return [
        (
            row.entry_date,
            row.event,
            row.reverses_id,
            [(line.account, line.debit_cents, line.credit_cents) for line in found if line.entry_id == row.id],
        )
        for row in rows
    ]


POSTED = [("expense_software", 12_000, 0), ("payable", 0, 12_000)]
REVERSED = [("expense_software", 0, 12_000), ("payable", 12_000, 0)]


def test_the_chart_has_an_expense_account_for_each_bill_category():
    codes = [account.code for account in ledger.ACCOUNTS]
    assert codes[:6] == ["cash", "receivable", "payable", "tax_payable", "owners_equity", "revenue"]
    assert codes[6:] == [f"expense_{category}" for category in CATEGORIES]


def test_agreeing_posts_the_entry_a_record_calls_for(database):
    agree(entry(), "added")
    assert journal() == [(TODAY, "added", None, POSTED)]


def test_agreeing_again_posts_nothing_even_with_another_description(database):
    agree(entry(), "added")
    agree(entry(description="Bill 7 renamed"))
    assert len(journal()) == 1


@pytest.mark.parametrize(
    "changed",
    [{"cents": 13_000}, {"on": date(2026, 10, 1)}, {"account": "expense_travel"}],
    ids=["amount", "date", "account"],
)
def test_a_changed_entry_is_reversed_and_posted_again(database, changed):
    agree(entry(), "added")
    agree(entry(**changed))
    added, reversal, new = journal()
    assert reversal == (TODAY, "changed", 1, REVERSED)
    assert (new[0], new[2]) == (changed.get("on", TODAY), None)
    assert new[3] != added[3] or new[0] != added[0]


@pytest.mark.parametrize("cleared", [None, entry(cents=0)], ids=["no entry", "an entry for nothing"])
def test_an_entry_no_longer_called_for_is_reversed_once(database, cleared):
    agree(entry(), "added")
    agree(cleared, "deleted")
    agree(cleared, "deleted")
    assert journal() == [(TODAY, "added", None, POSTED), (TODAY, "deleted", 1, REVERSED)]


def test_an_entry_for_nothing_is_never_posted(database):
    agree(entry(cents=0), "added")
    assert journal() == []


def test_lines_that_dont_balance_are_refused(database):
    lopsided = ledger.Entry(
        SLOT, TODAY, (ledger.Line("cash", debit_cents=2), ledger.Line("payable", credit_cents=1)), "Bill 7"
    )
    with pytest.raises(ledger.UnbalancedEntry):
        agree(lopsided, "added")
    assert journal() == []


# What the saves post, read through the API.

TODAY_TEXT = TODAY.isoformat()
ALEX, DANA = users.TEAMMATES[0].id, users.TEAMMATES[1].id


def entries(api, query: str = "") -> list[dict[str, Any]]:
    reply = api.get(f"/api/accounting/entries{query}")
    assert reply.status_code == 200, reply.text
    return reply.json()["entries"]


def posted(api) -> list[dict[str, Any]]:
    """Every entry, in the order posted."""
    return sorted(entries(api), key=lambda entry: entry["id"])


def lines(entry: dict[str, Any]) -> list[tuple[str, int, int]]:
    return [(line["account"], line["debit_cents"], line["credit_cents"]) for line in entry["lines"]]


def debit(account: str, cents: int) -> tuple[str, int, int]:
    return account, cents, 0


def credit(account: str, cents: int) -> tuple[str, int, int]:
    return account, 0, cents


def cancels(reversal: dict[str, Any], original: dict[str, Any]) -> bool:
    """The same record, date, description and accounts, with each side swapped."""
    same = all(reversal[key] == original[key] for key in ("date", "kind", "description"))
    swapped = [(account, credits, debits) for account, debits, credits in lines(original)]
    return same and reversal["reverses_id"] == original["id"] and lines(reversal) == swapped


def send(api, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    reply = api.request(method, path, json=body)
    assert reply.is_success, reply.text
    return reply.json() if reply.content else None


@pytest.fixture
def supplier(make) -> int:
    return make.organization("Northwind Software")


@pytest.fixture
def add_bill(api, supplier):
    def add(**values: Any) -> dict[str, Any]:
        body = {
            "organization_id": supplier,
            "bill_number": "4471",
            "bill_date": "2026-10-01",
            "amount_cents": 124_000,
            "tax_cents": 11_005,
            "category": "software",
            **values,
        }
        return send(api, "post", "/api/bills", body)

    return add


def opening(api, cents: int | None, on: str | None = "2026-01-01") -> None:
    body = {"company_name": "Plainsong Systems", "opening_balance_cents": cents, "opening_balance_on": on}
    send(api, "patch", "/api/settings", body)


# Entries (J2, J3)


def test_an_issued_invoice_debits_receivable_and_credits_revenue_and_tax(api, billing):
    invoice = billing.issued()
    [entry] = entries(api)
    assert (entry["date"], entry["kind"]) == (TODAY_TEXT, "invoice")
    assert lines(entry) == [debit("receivable", 5_389), credit("revenue", 4_950), credit("tax_payable", 439)]
    assert entry["source"] == {"type": "invoice", "id": invoice["id"], "invoice_id": None, "deleted": False}


def test_an_invoice_with_no_tax_has_no_tax_line(api, billing):
    send(api, "patch", "/api/settings", {"tax_rate": "0"})
    billing.issued()
    [entry] = entries(api)
    assert lines(entry) == [debit("receivable", 4_950), credit("revenue", 4_950)]


def test_a_payment_debits_cash_and_credits_receivable_on_the_day_it_was_paid(api, billing):
    invoice = billing.issued(on=date(2026, 10, 1))
    paid = billing.pay(invoice, 1_000, on=date(2026, 10, 5))
    entry = posted(api)[-1]
    assert (entry["date"], lines(entry)) == ("2026-10-05", [debit("cash", 1_000), credit("receivable", 1_000)])
    assert entry["source"] == {
        "type": "payment",
        "id": paid["payments"][0]["id"],
        "invoice_id": invoice["id"],
        "deleted": False,
    }


def test_a_paid_bill_has_its_own_entry_and_the_paid_one_with_tax_in_the_expense(api, add_bill):
    add_bill(paid_on="2026-10-20")
    own, paid = posted(api)
    assert (own["date"], own["kind"]) == ("2026-10-01", "bill")
    assert lines(own) == [debit("expense_software", 135_005), credit("payable", 135_005)]
    assert (paid["date"], paid["kind"]) == ("2026-10-20", "bill_payment")
    assert lines(paid) == [debit("payable", 135_005), credit("cash", 135_005)]


def test_a_bill_for_nothing_has_no_entry(api, add_bill):
    add_bill(amount_cents=0, tax_cents=0, paid_on="2026-10-20")
    assert entries(api) == []


@pytest.mark.parametrize(
    ("cents", "expected"),
    [
        (4_000_000, [[debit("cash", 4_000_000), credit("owners_equity", 4_000_000)]]),
        (-2_500, [[debit("owners_equity", 2_500), credit("cash", 2_500)]]),
        (0, []),
    ],
    ids=["above zero", "overdrawn", "zero"],
)
def test_the_opening_balance_debits_cash_and_credits_equity_the_other_way_below_zero(api, cents, expected):
    opening(api, cents)
    assert [lines(entry) for entry in entries(api)] == expected


def test_drafts_and_quotes_post_nothing(api, billing, open_deal):
    billing.draft()
    product = billing.products["Pro license"]
    quote = {"deal_id": open_deal, "lines": [{"product_id": product, "quantity": 1, "unit_price_cents": 4950}]}
    sent = send(api, "post", "/api/quotes", quote)
    send(api, "post", f"/api/quotes/{sent['id']}/send", {})
    assert entries(api) == []


# Reversals (J4)


def test_voiding_reverses_the_invoices_entry(api, billing):
    invoice = billing.issued(on=date(2026, 10, 1))
    send(api, "post", f"/api/invoices/{invoice['id']}/void", {})
    issued, reversal = posted(api)
    assert cancels(reversal, issued)
    assert reversal["event"] == "voided"


def test_deleting_a_payment_reverses_its_entry(api, billing):
    invoice = billing.issued(on=date(2026, 10, 1))
    paid = billing.pay(invoice, 1_000, on=date(2026, 10, 5))
    send(api, "delete", f"/api/invoices/{invoice['id']}/payments/{paid['payments'][0]['id']}")
    _issued, payment, reversal = posted(api)
    assert cancels(reversal, payment)
    assert (reversal["event"], reversal["source"]["deleted"]) == ("deleted", True)
    assert payment["source"]["deleted"] is True


@pytest.mark.parametrize(
    ("change", "new_date", "new_account", "new_total"),
    [
        ({"bill_date": "2026-09-15"}, "2026-09-15", "expense_software", 135_005),
        ({"category": "travel"}, "2026-10-01", "expense_travel", 135_005),
        ({"amount_cents": 100_000}, "2026-10-01", "expense_software", 111_005),
        ({"tax_cents": 0}, "2026-10-01", "expense_software", 124_000),
    ],
    ids=["date", "category", "amount", "tax"],
)
def test_a_changed_bill_is_reversed_and_posted_again(api, add_bill, change, new_date, new_account, new_total):
    bill = add_bill()
    send(api, "patch", f"/api/bills/{bill['id']}", change)
    old, reversal, new = posted(api)
    assert cancels(reversal, old)
    assert (new["date"], new["reverses_id"], new["event"]) == (new_date, None, "changed")
    assert lines(new) == [debit(new_account, new_total), credit("payable", new_total)]


def test_a_bill_marked_paid_then_unpaid_posts_and_reverses_the_paid_entry(api, add_bill):
    bill = add_bill()
    send(api, "patch", f"/api/bills/{bill['id']}", {"paid_on": "2026-10-20"})
    send(api, "patch", f"/api/bills/{bill['id']}", {"paid_on": None})
    _own, paid, reversal = posted(api)
    assert (paid["kind"], paid["event"], reversal["event"]) == ("bill_payment", "marked_paid", "marked_unpaid")
    assert cancels(reversal, paid)


@pytest.mark.parametrize("change", [{"paid_on": "2026-10-25"}, {"amount_cents": 100_000}], ids=["paid date", "total"])
def test_a_paid_bills_changed_date_or_total_posts_its_paid_entry_again(api, add_bill, change):
    bill = add_bill(paid_on="2026-10-20")
    send(api, "patch", f"/api/bills/{bill['id']}", change)
    paid = [entry for entry in posted(api) if entry["kind"] == "bill_payment"]
    old, reversal, new = paid
    assert cancels(reversal, old)
    assert new["date"] == change.get("paid_on", "2026-10-20")


def test_a_new_category_leaves_the_paid_entry_as_it_is(api, add_bill):
    bill = add_bill(paid_on="2026-10-20")
    send(api, "patch", f"/api/bills/{bill['id']}", {"category": "travel"})
    assert [entry["kind"] for entry in posted(api)] == ["bill", "bill_payment", "bill", "bill"]


def test_deleting_a_bill_reverses_each_entry_not_already_reversed(api, add_bill):
    bill = add_bill(paid_on="2026-10-20")
    send(api, "delete", f"/api/bills/{bill['id']}")
    own, paid, own_reversal, paid_reversal = posted(api)
    assert cancels(own_reversal, own) and cancels(paid_reversal, paid)
    assert all(entry["source"]["deleted"] and entry["description"] == own["description"] for entry in posted(api))


def test_changing_the_opening_balances_amount_or_date_reverses_it_and_posts_again(api):
    opening(api, 1_000)
    opening(api, 2_000)
    opening(api, 2_000, "2026-02-01")
    first, undone, second, second_undone, third = posted(api)
    assert cancels(undone, first) and cancels(second_undone, second)
    assert (third["date"], third["event"]) == ("2026-02-01", "set")


def test_clearing_the_opening_balance_reverses_it(api):
    opening(api, 1_000)
    opening(api, None, None)
    entry, reversal = posted(api)
    assert cancels(reversal, entry)
    assert (reversal["event"], reversal["source"]["deleted"]) == ("removed", True)


@pytest.mark.parametrize(
    "change",
    [{"bill_number": "4472"}, {"due_date": "2026-12-01"}, {"notes": "Checked"}, {"organization_id": None}],
    ids=["number", "due date", "notes", "supplier"],
)
def test_an_edit_that_moves_no_money_posts_nothing(api, add_bill, make, change):
    bill = add_bill(paid_on="2026-10-20")
    if "organization_id" in change:
        change = {"organization_id": make.organization("Cloudline Hosting")}
    send(api, "patch", f"/api/bills/{bill['id']}", change)
    assert len(entries(api)) == 2


def test_another_setting_posts_nothing(api):
    opening(api, 1_000)
    send(api, "patch", "/api/settings", {"address": "1 Orchard Row", "opening_balance_cents": 1_000})
    assert len(entries(api)) == 1


# One transaction (J5)


def test_a_refused_save_posts_nothing(api, billing, add_bill):
    invoice = billing.issued()
    too_much = {"paid_on": TODAY_TEXT, "amount_cents": 999_999, "method": "card"}
    assert api.post(f"/api/invoices/{invoice['id']}/payments", json=too_much).status_code == 422
    bill = add_bill()
    assert api.patch(f"/api/bills/{bill['id']}", json={"paid_on": "2027-01-01"}).status_code == 422
    assert len(entries(api)) == 2


@pytest.fixture
def records(api, billing, add_bill) -> dict[str, str]:
    """One of everything a save can change, each as its address."""
    invoice = billing.issued()
    unpaid = billing.issued()
    paid = billing.pay(invoice, 1_000)
    bill = add_bill()
    draft = billing.draft()
    opening(api, 1_000)
    return {
        "invoice": f"/api/invoices/{invoice['id']}",
        "unpaid": f"/api/invoices/{unpaid['id']}",
        "payment": f"/api/invoices/{invoice['id']}/payments/{paid['payments'][0]['id']}",
        "draft": f"/api/invoices/{draft['id']}",
        "bill": f"/api/bills/{bill['id']}",
    }


SAVES = {
    "issue": ("post", "{draft}/issue", "draft"),
    "void": ("post", "{unpaid}/void", "unpaid"),
    "record a payment": ("post", "{invoice}/payments", "invoice"),
    "delete a payment": ("delete", "{payment}", "invoice"),
    "add a bill": ("post", "/api/bills", None),
    "edit a bill": ("patch", "{bill}", "bill"),
    "delete a bill": ("delete", "{bill}", "bill"),
    "the opening balance": ("patch", "/api/settings", None),
}


@pytest.mark.parametrize("save", SAVES)
def test_when_posting_fails_the_record_is_left_as_it_was(api, records, billing, supplier, monkeypatch, save):
    bodies = {
        "issue": {"lines": [billing.line("Pro license")]},
        "void": {},
        "record a payment": {"paid_on": TODAY_TEXT, "amount_cents": 100, "method": "card"},
        "add a bill": {
            "organization_id": supplier,
            "bill_number": "9",
            "bill_date": TODAY_TEXT,
            "amount_cents": 100,
            "category": "other",
        },
        "edit a bill": {"amount_cents": 1},
        "the opening balance": {"opening_balance_cents": 5},
    }
    method, path, record = SAVES[save]
    watched = records[record] if record else {"add a bill": "/api/bills", "the opening balance": "/api/settings"}[save]
    before = api.get(watched).json(), entries(api)

    def fail(*_args):
        raise RuntimeError("posting failed")

    monkeypatch.setattr(ledger, "agree", fail)
    with pytest.raises(RuntimeError, match="posting failed"):
        api.request(method, path.format(**records), json=bodies.get(save))

    assert (api.get(watched).json(), entries(api)) == before


# What's recorded (J6)


def test_each_entry_says_what_happened_who_did_it_and_when(billing, sign_in_as, add_bill):
    invoice = billing.issued()
    api = sign_in_as(DANA)
    paid = billing.pay(invoice, 1_000)
    send(api, "delete", f"/api/invoices/{invoice['id']}/payments/{paid['payments'][0]['id']}")
    bill = add_bill()
    sign_in_as(ALEX)
    send(api, "delete", f"/api/bills/{bill['id']}")
    opening(api, 1_000)

    recorded = [
        (entry["event"], entry["description"], entry["created_by"]["id"], entry["created_at"]) for entry in posted(api)
    ]

    number, when = invoice["number"], "2026-10-31T15:00:00Z"
    assert recorded == [
        ("issued", f"Invoice {number}", ALEX, when),
        ("recorded", f"Payment on {number}", DANA, when),
        ("deleted", f"Payment on {number}", DANA, when),
        ("added", "Bill 4471 from Northwind Software", DANA, when),
        ("deleted", "Bill 4471 from Northwind Software", ALEX, when),
        ("set", "Opening balance", ALEX, when),
    ]


# Catching up (J7, J8)


def catch_up() -> None:
    with db.writing() as conn:
        cli.catch_up_books(conn)


ISSUED_AT = {"issue_date": date(2026, 9, 1), "subtotal_cents": 1_000, "tax_cents": 0, "total_cents": 1_000}


@pytest.fixture
def from_before_the_books(make, supplier) -> dict[str, int]:
    """Records put straight in the database, as they were before there were books."""
    with db.writing() as conn:
        users.add_missing_teammates(conn)
    deal = make.deal()
    issued = make.invoice(deal, status="issued", number="INV-0001", issued_by=ALEX, **ISSUED_AT)
    voided = make.invoice(deal, status="void", number="INV-0002", issued_by=ALEX, voided_by=DANA, **ISSUED_AT)
    before_sign_in = make.invoice(deal, status="issued", number="INV-0003", **ISSUED_AT)
    make.invoice(deal)
    payment = make.payment(issued, 400, created_by=DANA)
    bill = make.bill(supplier, "4471", paid_on=TODAY, created_by=ALEX, updated_by=DANA)
    make.bill(supplier, "4472", amount_cents=0)
    with db.writing() as conn:
        conn.execute(
            update(company_settings).values(
                opening_balance_cents=5_000, opening_balance_on=date(2026, 1, 1), updated_by=DANA
            )
        )
    return {"issued": issued, "voided": voided, "before sign-in": before_sign_in, "payment": payment, "bill": bill}


def put_down(api) -> list[tuple]:
    return [
        (
            entry["kind"],
            entry["source"]["id"],
            entry["event"],
            entry["created_by"] and entry["created_by"]["id"],
        )
        for entry in posted(api)
    ]


def test_records_from_before_the_books_are_posted_and_put_down_to_who_they_name(api, from_before_the_books):
    ids = from_before_the_books
    catch_up()
    assert sorted(put_down(api), key=str) == sorted(
        [
            ("invoice", ids["issued"], "issued", ALEX),
            ("invoice", ids["voided"], "issued", ALEX),
            ("invoice", ids["voided"], "voided", DANA),
            ("invoice", ids["before sign-in"], "issued", None),
            ("payment", ids["payment"], "recorded", DANA),
            ("bill", ids["bill"], "added", ALEX),
            ("bill_payment", ids["bill"], "marked_paid", DANA),
            ("opening_balance", 1, "set", DANA),
        ],
        key=str,
    )
    original, reversal = [entry for entry in posted(api) if entry["source"]["id"] == ids["voided"]][-2:]
    assert cancels(reversal, original)


def test_catching_up_again_writes_nothing(api, from_before_the_books):
    catch_up()
    before = entries(api)
    catch_up()
    assert entries(api) == before


def test_records_changed_or_deleted_behind_the_books_back_are_put_right(api, from_before_the_books):
    ids = from_before_the_books
    catch_up()
    count = len(entries(api))
    with db.writing() as conn:
        conn.execute(update(bills).where(bills.c.id == ids["bill"]).values(amount_cents=7, paid_on=None))
        conn.execute(delete(payments).where(payments.c.id == ids["payment"]))
        conn.execute(update(company_settings).values(opening_balance_cents=None, opening_balance_on=None))

    catch_up()

    new = posted(api)[count:]
    assert sorted((entry["kind"], entry["event"], entry["reverses_id"] is not None) for entry in new) == [
        ("bill", "changed", False),
        ("bill", "changed", True),
        ("bill_payment", "marked_unpaid", True),
        ("opening_balance", "removed", True),
        ("payment", "deleted", True),
    ]
    assert balances(api)["payable"] == 7
    assert balances(api)["cash"] == 0


def statements_to_catch_up() -> int:
    statements: list[str] = []

    def count(_conn, _cursor, statement, *_rest) -> None:
        statements.append(statement)

    event.listen(db.engine(), "before_cursor_execute", count)
    try:
        catch_up()
    finally:
        event.remove(db.engine(), "before_cursor_execute", count)
    return len(statements)


@pytest.mark.parametrize("records", [1, 40], ids=["a few records", "many"])
def test_catching_up_takes_the_same_few_queries_whatever_the_number_of_records(make, records):
    """Each is a round trip to the shared app's database, and it runs before the app answers."""
    supplier, deal = make.organization(), make.deal()
    for number in range(records):
        make.bill(supplier, str(number), paid_on=TODAY)
        invoice = make.invoice(deal, status="void", number=f"INV-{number}", **ISSUED_AT)
        make.invoice(deal, status="issued", number=f"INV-A{number}", **ISSUED_AT)
        make.payment(invoice, 100)
    # The reads: issued invoices, payments, bills, the settings and the journal. Then entries
    # and lines, for the new ones and for the void invoices' reversals.
    assert statements_to_catch_up() == 9
    assert statements_to_catch_up() == 5


def test_the_app_catches_the_books_up_as_it_starts(api, make):
    bill = make.bill()
    with TestClient(api.app, base_url=LOCAL):
        pass
    [entry] = entries(api)
    assert entry["source"]["id"] == bill


# What the reports will read (J10)


def balances(api, on: str = "9999-12-31") -> dict[str, int]:
    reply = api.get(f"/api/accounting/balances?on={on}")
    assert reply.status_code == 200, reply.text
    return {row["account"]: int(row["balance_cents"]) for row in reply.json()["accounts"]}


@pytest.fixture
def year_end(api, add_bill) -> None:
    """An opening balance of $100 in November, a software bill in December, paid in February, and
    a travel bill in February."""
    opening(api, 10_000, "2025-11-01")
    add_bill(bill_date="2025-12-31", amount_cents=3_000, tax_cents=0, paid_on="2026-02-01")
    add_bill(bill_number="2", bill_date="2026-02-10", amount_cents=500, tax_cents=0, category="travel")


@pytest.mark.parametrize(
    ("on", "cash", "payable"),
    [("2026-01-31", 10_000, 3_000), ("2026-02-01", 7_000, 0), ("2026-02-02", 7_000, 0)],
    ids=["the day before", "the day of", "the day after"],
)
def test_a_balance_counts_the_entries_up_to_and_including_its_date(api, year_end, on, cash, payable):
    found = balances(api, on)
    assert (found["cash"], found["payable"]) == (cash, payable)


def test_every_account_is_positive_on_the_side_that_raises_it(api, year_end, billing):
    billing.issued()
    reply = api.get("/api/accounting/balances").json()
    assert reply["on"] == TODAY_TEXT
    assert [row["account"] for row in reply["accounts"]] == [account.code for account in ledger.ACCOUNTS]
    assert {row["account"]: row["balance_cents"] for row in reply["accounts"] if row["balance_cents"] != "0"} == {
        "cash": "7000",
        "receivable": "5389",
        "payable": "500",
        "tax_payable": "439",
        "owners_equity": "10000",
        "revenue": "4950",
        "expense_software": "3000",
        "expense_travel": "500",
    }


def test_monthly_totals_run_from_the_first_entrys_month_to_the_lasts(api, year_end):
    months = api.get("/api/accounting/months").json()["months"]
    assert [month["month"] for month in months] == ["2025-11", "2025-12", "2026-01", "2026-02"]
    by_month = {month["month"]: {row["account"]: row for row in month["accounts"]} for month in months}
    assert all(len(accounts) == len(ledger.ACCOUNTS) for accounts in by_month.values())
    assert {row["net_cents"] for row in by_month["2026-01"].values()} == {"0"}
    assert by_month["2026-02"]["cash"] == {
        "account": "cash",
        "debit_cents": "0",
        "credit_cents": "3000",
        "net_cents": "-3000",
    }
    assert by_month["2026-02"]["payable"] == {
        "account": "payable",
        "debit_cents": "3000",
        "credit_cents": "500",
        "net_cents": "-2500",
    }


def test_with_no_entries_there_are_no_months(api):
    assert api.get("/api/accounting/months").json() == {"months": []}


@pytest.mark.parametrize(
    ("query", "dates"),
    [
        ("", ["2025-11-01", "2025-12-31", "2026-02-01", "2026-02-10"]),
        ("?account=cash", ["2025-11-01", "2026-02-01"]),
        ("?since=2025-12-31&until=2026-02-01", ["2025-12-31", "2026-02-01"]),
        ("?account=payable&since=2026-02-01", ["2026-02-01", "2026-02-10"]),
        ("?account=revenue", []),
    ],
    ids=["all", "one account", "between two dates", "both", "none"],
)
def test_entries_by_account_and_date_come_with_all_their_lines(api, year_end, query, dates):
    found = entries(api, query)
    assert [entry["date"] for entry in found] == dates
    assert all(len(entry["lines"]) == 2 for entry in found)


@pytest.mark.parametrize(
    ("path", "field", "message"),
    [
        ("balances?on=soon", "on", "Choose a date"),
        ("entries?account=bank", "account", "Choose an account"),
        ("entries?since=2026-13-01", "since", "Choose a date"),
        ("entries?until=today", "until", "Choose a date"),
    ],
)
def test_a_bad_account_or_date_is_refused(api, path, field, message):
    reply = api.get(f"/api/accounting/{path}")
    assert (reply.status_code, reply.json()["fields"]) == (422, {field: message})


# Cash (J11)


def seed_on(api, monkeypatch, day: date) -> None:
    api.app.dependency_overrides[db.local_today] = lambda: day
    monkeypatch.setattr(db, "local_today", lambda: day)
    with db.writing() as conn:
        cli.fill_sample(conn)


def cash_on_the_dashboard_and_in_the_books(api, day: date) -> tuple[int, int]:
    return int(api.get("/api/cash-flow").json()["cash_today"]), balances(api, day.isoformat())["cash"]


@pytest.mark.parametrize("day", [date(2027, 1, 1), date(2027, 3, 1), TODAY], ids=str)
def test_on_the_sample_data_the_ledgers_cash_is_the_dashboards(api, monkeypatch, day):
    seed_on(api, monkeypatch, day)
    dashboard, books = cash_on_the_dashboard_and_in_the_books(api, day)
    assert dashboard == books


def test_money_paid_before_the_opening_balance_is_in_the_books_and_not_the_cash_flow(api, add_bill):
    opening(api, 10_000, "2026-10-10")
    add_bill(amount_cents=300, tax_cents=0, paid_on="2026-10-05")
    assert cash_on_the_dashboard_and_in_the_books(api, TODAY) == (10_000, 9_700)
