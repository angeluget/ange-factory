# Plan: the books

This plan turns the intent, and the spec already updated on this branch, into build work. Ids such as J4 are the spec's requirements, mostly in `docs/specs/accounting.md`. The intent wins over the spec, and the spec wins over this plan. If the build shows the spec is wrong, fix the spec in the same change and say so in `docs/STATUS.md`.

The plan ends with the build. ui-check, the review and `docs/IMPROVE.md` come after it.

There's no new dependency. SQLAlchemy, Alembic, React Router and lucide-react cover everything.

## Files that change

### What the parts agree on

**`ledger.py`, between it and the areas**

- `ACCOUNTS`: the twelve accounts of J1 in order, each with its code, name and kind. The expense codes are `expense_` plus each bill category.
- `Line(account, debit_cents, credit_cents)`.
- `Slot(source, source_id, kind)`: the one place in the books a record's entry goes, such as a bill's `bill_payment`.
- `Entry(slot, on, lines, description, invoice_id=None)`: what a record calls for now. Lines of zero are dropped, and an entry with no lines is no entry (J2).
- `agree(conn, slot, entry, event, by, at)`: given the entry the record calls for, or None, it reverses the slot's live entry if the date, accounts or amounts differ, and posts the new one (J4). It refuses lines that don't balance.
- `catch_up(conn, wanted, at)`: the same for every record at once (J7). Each item is an entry, who it's put down to, and whether it's also cancelled and by whom, for a void invoice. A live entry in a slot nothing wants is reversed. It reads the journal in a fixed number of queries and inserts in bulk.

**Each area's `books.py`**

- One function per kind of save, which the routes call inside their own `db.writing()`.
- `wanted(conn)`: what every one of its records calls for, for `catch_up`, read in a fixed number of queries. All three areas' lists go to one call, because a live entry nothing wants is reversed.

**API** (J10, `backend.md`)

- `GET /api/accounting/balances?on=` gives `{on, accounts: [{account, name, kind, balance_cents}]}`, all twelve.
- `GET /api/accounting/months` gives `{months: [{month, accounts: [{account, debit_cents, credit_cents, net_cents}]}]}`, every month from the first entry's to the last's, or none.
- `GET /api/accounting/entries?account=&since=&until=` gives `{entries: [...]}`, each with `id`, `date`, `source: {type, id, invoice_id, deleted}`, `kind`, `event`, `description`, `reverses_id`, `created_by`, `created_at` and `lines: [{account, debit_cents, credit_cents}]`.
- Balances and monthly sums are strings of digits (`api.CentsSum`). A line's amounts are numbers.

### Backend: new files

| File | What it holds |
|---|---|
| `backend/accountable/ledger.py` | The accounts, the `journal_entries` and `journal_lines` tables, and the parts above. It names no area |
| `backend/accountable/invoices/books.py` | Issue and void, payment recorded and deleted, and `wanted` |
| `backend/accountable/bills/books.py` | A bill's two slots from how it was and how it is, for add, edit and delete, with J6's events, and `wanted` |
| `backend/accountable/company/books.py` | The opening balance's entry, the reversed sides below zero (J3), and `wanted` |
| `backend/accountable/accounting/__init__.py` | Empty |
| `backend/accountable/accounting/router.py` | The three reads and their queries. Sums are grouped by account and date in the database, and Python folds dates into months |
| `backend/accountable/accounting/schemas.py` | The replies' models and `FIELD_MESSAGES` for `on`, `account`, `since` and `until` |
| `backend/accountable/migrations/versions/0012_journal.py` | The two tables, empty, with their checks, indexes and row-level security on Postgres. No posting rules |

### Backend: existing files

| File | Change |
|---|---|
| `invoices/routers/invoices.py` | Issuing and voiding post, in the same transaction |
| `invoices/routers/payments.py` | Recording and deleting post. Deleting takes `user` and `now` |
| `bills/router.py` | Add, edit and delete post. Delete takes `user` and `now`. A save that alters nothing still writes nothing |
| `company/router.py` | A save that alters the opening balance's amount or date posts |
| `bills/sample_data.py` | A sample bill that would be paid before the first day of the cash flow's first month is paid on that day instead (M3, J11) |
| `cli.py` | `catch_up_books(conn)`, which gathers the three areas' `wanted`. `fill_sample` ends with it, and `empty` calls it after the wipe, in the same transaction |
| `main.py` | The accounting `Area`, last in the list. The lifespan runs `catch_up_books` in `db.writing()` after `prepare_database` |
| `migrations/env.py` | Imports `ledger`, so its tables are in the metadata |

Paths are under `backend/accountable/`.

### Frontend

| File | Change |
|---|---|
| `frontend/src/accounting/pages/AccountingPage.tsx` | New. The heading, the four links, and the panel with a page's name and words (J12) |
| `frontend/src/accounting/pages/ProfitAndLoss.tsx`, `BalanceSheet.tsx`, `Journal.tsx`, `AgedBalances.tsx` | New. Each gives `AccountingPage` its words, exactly as J12 has them |
| `frontend/src/App.tsx` | The Accounting section with lucide's `BookOpen`, the four routes, and `/accounting` replacing itself with Profit and loss |
| `frontend/src/components/Shell.tsx` | The breakpoint moves from 1536px to 1680px, with 6px padding and 16px gaps below it (N1). The comment changes to match |
| `frontend/src/components/Search.tsx` | 140px wide below 1680px, 180px from there |

### Tests

New: `backend/tests/test_books_checks.py`, `books_changes.py` and `test_books.py`, `frontend/src/accounting/pages/Accounting.test.tsx` and `e2e/accounting.spec.ts`. Proof says what each holds.

Existing tests that change:

| File | Change |
|---|---|
| `backend/tests/test_layout.py` | The areas found include `accounting`, and `ledger.py` joins the modules that never name an area |
| `backend/tests/test_migrations.py` | `0012` on a database at `0011`, and its Postgres SQL: `bigint` cents and row-level security on both tables |
| `backend/tests/test_cli.py` | Seed and empty clear the journal and post what's left |
| `backend/tests/test_sample_data.py` | No sample bill or payment before the opening balance's date |
| `backend/tests/test_limits.py` | Balances and monthly totals under 200ms at the limits, after a catch-up (Q1) |
| `frontend/src/App.test.tsx` | Ten links, at each place that counts nine, the list of sections and their addresses |
| `e2e/start.spec.ts` | Ten sections, with Accounting in the walk. Its heading is "Accounting" and its link stays current |
| `e2e/menu.spec.ts` | The count of section links and the pattern of their names |
| `e2e/settings.spec.ts` | The count of section links |
| `e2e/quality.spec.ts` | Icons from 1680px, ten links, Accounting in the tab order, and the four pages in the walks through every screen |

### Docs

| File | Change |
|---|---|
| `docs/specs/*.md`, `docs/spec.md` | Already updated. The build adds what else it settles |
| `docs/STATUS.md` | The books added to what's done. The SQL under Clear the sample data truncates `journal_lines` and `journal_entries` too. The deploy note in W11 |
| `AGENTS.md` | One line under Checks and tests: never edit `backend/tests/test_books_checks.py` |

## Order of work

Each step ends with its tests passing.

1. **Baseline.** Run `npm run check:quick` before changing anything, and note any failure and every unit test it names as taking a second or more. This computer is slow, so there may be some already.
2. **Sample bills.** Write the test that seeds several days, including Jan 1, 2027 and Mar 1, 2027, and see it fail. Then move those paid dates.
3. **The journal.** `ledger.py`, `0012`, `env.py` and the layout and migration tests, with `agree` tested directly: post, no change, reverse and repost, clear, unbalanced lines.
4. **The four checks.** Write `books_changes.py` and `test_books_checks.py`, and see them fail for want of entries. Add the balances and entries routes and the `accounting` area, which the checks read through.
5. **Posting on save,** one area at a time: invoices and payments, then bills, then the opening balance. Write each area's rows of J4 in `test_books.py` as it goes.
6. **Catching up.** `catch_up`, each `wanted`, `cli.py` and `main.py`. The checks on the sample data pass from here.
7. **Monthly totals** and the rest of the reads, with the limits test.
8. **Frontend:** the pages and their test, then the section, the top bar and `App.test.tsx`.
9. **End-to-end tests:** write `e2e/accounting.spec.ts` and update the four others. The lead runs them.
10. **Docs,** then `npm run format` and `npm run check:quick`. Fix what fails, and bring every unit test it names, old or new, under a second without weakening what it checks.

## Risks

| Risk | What we do about it |
|---|---|
| A save path posts nothing, so the books drift. Catching up at the next start would hide it | `books_changes.py` covers every row of J4, and the checks run after each step with no restart or catch-up in between |
| Catching up is slow on Supabase, where each query is a round trip, and it runs before the app answers | A fixed number of reads and bulk inserts. A test counts the queries for a small and a large set of records, and a second run writes nothing |
| Catching up fails on a real record, and the shared app won't start | Test it on records from before sign-in, void invoices, deleted suppliers' descriptions, zero tax and zero totals. It runs in one transaction, so a failure changes nothing, and Render keeps the old version serving when a deploy fails |
| The old version saves a record while the first deploy switches over | W11: deploy when nobody's using the app, or restart once. This is in `docs/STATUS.md` |
| Catching up adds time to every test that seeds, and the limits test posts thousands of entries | Bulk inserts. Seeded databases are built once a file and copied. Step 1's baseline shows what was slow before |
| `test_books_checks.py` can't be edited later, but a later change may alter a request or add a kind of change | It holds only the four checks and reads only the API's replies. The changes are made in `books_changes.py`, which later changes may edit |
| Existing tests put half-filled records straight in the database, such as an issued invoice with no number, and posting on them fails | Give the fixture's record what a real one has. Don't add a fallback to the posting code for a record the app can't make |
| Ten links don't fit on a real screen, or with another font rendering | The widths were measured in Chrome, with 38px to spare at 1280px. `e2e/quality.spec.ts` checks one line at 1280px with the widest date |
| `frontend/src/layout.test.ts` finds areas by `queries.ts`, so `accounting/` isn't held to its rules yet | The pages import only `components/`. The reports add `queries.ts`, and the rules apply from then |
| The end-to-end tests aren't run during the build | They're written with exact waits, and the lead runs `npm run check` on their computer. The build reports that they haven't been run |

## Proof

### Unit tests: backend

`test_books_checks.py` (J9). Four checks, each read from the API's replies: every entry balances, all debits equal all credits, Receivable equals the sum of `owed_cents` over the invoices, and Payable equals the sum of `total_cents` over the unpaid bills. They run on the sample data, and after each step of `books_changes.py`: issue, pay in part, pay in full, delete a payment, void, add a bill unpaid and paid, edit its amount, category and date, mark it paid and unpaid, edit it while paid, delete it, and set, change and clear the opening balance.

`test_books.py`:

- **Entries (J2, J3):** each entry line by line, zero tax, a zero total, and an opening balance of zero and below zero. Drafts and quotes post nothing.
- **Reversals (J4):** each row of the table, with the reversal the same date and accounts and the sides swapped. An edit to a bill's supplier, number, due date or notes, or to another setting, posts nothing. A new category leaves the paid entry.
- **One transaction (J5):** a refused save posts nothing, and with posting made to fail, each kind of save leaves the record as it was.
- **What's recorded (J6):** the source, the payment's invoice, kind, event, description, who and when, including for a deleted bill and payment.
- **Catching up (J7, J8):** records from before the books, void invoices and records from before sign-in included, with who each entry is put down to. A second run writes nothing. A record changed or deleted behind the books' back is put right. After `seed` and `empty`, and at the app's start.
- **Reads (J10):** balances on the day before, the day of and the day after an entry, each account's normal side, monthly totals across the turn of a year and with a month with nothing, entries filtered by account and by both dates, `deleted`, and a bad `account` or date refused.
- **Cash (J11):** on the sample data seeded on several days, a 1st of a month included, the ledger's Cash today equals `cash_today` from `GET /cash-flow`. A payment before the opening balance's date makes them differ by its amount.

The other backend changes are under Files that change. `test_every_route.py` picks up the three new routes by itself, for sign-in and bad input.

### Unit tests: frontend

`Accounting.test.tsx` (J12), through `App`: each page's heading, words and tab title, the four links in order with the current one marked, `/accounting` going on to Profit and loss with Back leaving the section, and the top bar's link current on all four. `App.test.tsx` checks ten sections in order.

### End-to-end tests

`e2e/accounting.spec.ts`:

- From the top bar to each of the four pages, with a refresh on each, and Back (N2).
- The four pages in light and dark mode, with no console errors.
- On the sample data, the ledger's Cash today equals the dashboard's figure on screen (success criterion 4).
- Issue an invoice, record a payment and add a paid bill in the app, then read the balances through the API and see each move.

The updated `quality.spec.ts`, `start.spec.ts`, `menu.spec.ts` and `settings.spec.ts` cover the ten sections and the top bar's widths.

### Success criteria

| Criterion | Proved by |
|---|---|
| 1. `npm run check` passes | The build runs `npm run check:quick`. The lead runs `npm run check` |
| 2. Exactly the entries, and exact reversals | `test_books.py`: Entries and Reversals |
| 3. Receivable, Payable and the books agree | `test_books_checks.py` |
| 4. Ledger Cash equals the dashboard's | `test_books.py`: Cash, and `e2e/accounting.spec.ts` |
| 5. The section and its four pages | `Accounting.test.tsx` and `e2e/accounting.spec.ts` |
| Every unit test under a second | The slow tests `npm run check:quick` names, in step 10 |
