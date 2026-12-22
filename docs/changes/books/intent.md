# Intent: the books

## Problem

Accountable records invoices, payments and bills, but it keeps no books. Nobody can see whether the business is making a profit, what it owns and owes on a given day, or check that the figures add up the way an accountant would.

## Proposed outcome

Accountable keeps double-entry books in the background. Every event that moves money posts a journal entry: issuing or voiding an invoice, recording or deleting a payment, adding, changing or deleting a bill, marking a bill paid or unpaid, and the opening cash balance in Settings. The records that already exist get their entries too, so the books are complete from the first day.

A new Accounting section in the menu has four pages for the reports to come: Profit and loss, Balance sheet, Journal and Aged balances. For now each says the report is coming soon. The backend gives those reports what they'll need: any account's balance on a given date, each account's totals month by month, and the entries behind any figure, each linking to the invoice, payment or bill it came from.

## Constraints

- A fixed chart of accounts: Cash, Receivable, Payable, Tax payable, Owner's equity, Revenue, and one expense account for each bill category (Software, Contractors, Travel, Office, Marketing and Other).
- Issuing an invoice debits Receivable with its total, and credits Revenue with its subtotal and Tax payable with its tax, on the issue date. A payment debits Cash and credits Receivable, on the payment date.
- A bill debits the expense account for its category with its total, tax included, and credits Payable, on the bill date. Tax on a bill counts as part of the expense, since Accountable doesn't claim tax back. Marking a bill paid debits Payable and credits Cash, on the date it was paid.
- The opening balance in Settings debits Cash and credits Owner's equity, on its date.
- Every entry balances: its debits equal its credits, to the cent. Amounts are whole cents.
- Entries are never changed or deleted. When something is voided, deleted, changed or undone, a reversing entry cancels the old one, dated the same as the entry it reverses, and a changed bill or opening balance then posts a new entry. That way every month's figures still match the records.
- An entry is posted in the same database transaction as the change that causes it, so a record never exists without its entry, or an entry without its record.
- Each entry records which record it came from, what kind of event it was, and who made the change.
- The four checks below run in their own test file, backend/tests/test_books_checks.py, which no later change may edit: every entry balances; the books as a whole balance; Receivable equals what the issued invoices say is still owed; Payable equals the total of the unpaid bills.
- The Accounting pages follow the app's design, in light and dark mode, and each placeholder says plainly what the page will show.
- Every unit test, old and new, runs in under a second on this computer, because CI runs on a much slower machine.
- No new dependencies unless the plan makes the case for one.

## Not in this change

- The reports themselves.
- Entering journal entries by hand, or changing the chart of accounts.
- Closing a year, tax returns, or claiming tax back on bills.
- Bank accounts or reconciling with a bank statement.

## Success criteria

1. npm run check passes.
2. Every invoice issued, payment, void, bill, bill paid and opening balance has exactly the entries above, and a reversal cancels its entry exactly.
3. Receivable matches the invoices, Payable matches the bills, and the books balance, on the sample data and after every kind of change.
4. On a fresh copy with the sample data, the ledger's Cash today equals the cash balance the dashboard's cash flow chart shows for today.
5. The Accounting section appears in the menu with its four pages, each saying what's coming.

## Decisions

- "The menu" means the top bar, not the menu under your initials: Accounting becomes a tenth section there, after Bills, with its four pages inside it.
- Payments and paid bills dated before the opening balance still post to Cash, so the ledger's Cash can then differ from the dashboard's, which counts only from that date; the two must match on the sample data.
- A zero amount posts no line (so a zero opening balance or bill posts no entry), and a negative opening balance debits Owner's equity and credits Cash.
- A bill is reversed and posted again only when its entry's date, account or amount would change, so editing just its supplier, number, due date or notes posts nothing.
- `npm run seed`, `npm run empty` and the shared app's clearing steps reset the journal with the records (not counted as changing entries), and an opening balance that survives `empty` gets its entry again.
- A tenth link overflows the top bar by 50px at 1280px (measured), so below 1680px the links lose their icons and some padding, the gaps shrink and the search box is 140px; from 1680px it all looks as it does today.
- Some seeding days (Jan 1, 2027, for one) leave a sample bill paid before the opening balance's date, which would break success criterion 4, so the sample data changes to have none.
- Existing and sample records get their entries from one catch-up that runs at each start and after `seed` and `empty`, not from a second copy of the posting rules in the migration, and each is put down to whoever the record names.
- Records saved by the old version during the first deploy are picked up at the next start, so deploy it when nobody's using the app or restart once afterwards.
- Entries keep a short description, because they can't be changed later and a deleted record's entries still have to be named in the Journal.
- `test_books_checks.py` checks through the API's replies only, so a later change to the code or tables needn't edit it.
