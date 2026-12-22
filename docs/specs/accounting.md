# Spec: Accounting

Part of the [spec](../spec.md), which has the summary, the terms, the quality rules and the index of every area file.

Accountable keeps double-entry books behind the other sections. Nobody types into them: saving an invoice, a payment, a bill or the opening balance posts the journal entries. The Accounting section has a page for each report to come, and the backend already answers what those reports will ask.

## Chart of accounts

- **J1.** The chart is fixed: nobody adds, renames or removes an account.

| Account | Code in the API | Kind | Balance goes up with |
|---|---|---|---|
| Cash | `cash` | Asset | A debit |
| Receivable | `receivable` | Asset | A debit |
| Payable | `payable` | Liability | A credit |
| Tax payable | `tax_payable` | Liability | A credit |
| Owner's equity | `owners_equity` | Equity | A credit |
| Revenue | `revenue` | Revenue | A credit |
| Software, Contractors, Travel, Office, Marketing and Other | `expense_software`, `expense_contractors`, `expense_travel`, `expense_office`, `expense_marketing`, `expense_other` | Expense, one for each bill category (E6) | A debit |

## Journal entries

- **J2.** A journal entry has a date, two or more lines, each a debit or a credit of an amount to one account, and its debits equal its credits to the cent. Amounts are whole cents, more than 0. A line that would be for nothing is left out, so an invoice with no tax has no Tax payable line, and a bill with a total of zero or an opening balance of zero has no entry.
- **J3.** These are the entries, and there are no others:

| Record | Entry's date | Debit | Credit |
|---|---|---|---|
| Issued invoice | Its issue date | Receivable, the total | Revenue, the subtotal, and Tax payable, the tax |
| Payment | The day it was paid | Cash | Receivable |
| Bill | Its bill date | The expense account for its category, the total with tax | Payable |
| Paid bill, as well as the bill's own | The day it was paid | Payable | Cash |
| Opening balance | Its date | Cash | Owner's equity |

  Tax on a bill is part of the expense, because Accountable doesn't claim tax back. An opening balance below zero, for an overdrawn account, debits Owner's equity and credits Cash with the amount without its minus sign. Drafts and quotes have no entries.
- **J4.** An entry is never changed or deleted. A reversing entry cancels it: the same date and accounts, with each debit a credit and each credit a debit. An entry is reversed once at most, and a reversing entry is never reversed.

| What happens | What's posted |
|---|---|
| An invoice is issued (V11) | The invoice's entry |
| An invoice is voided (V14) | A reversal of it |
| A payment is recorded (V15) | The payment's entry |
| A payment is deleted (V17) | A reversal of it |
| A bill is added | The bill's entry, and the paid entry if it's added paid |
| A bill's bill date, category or total changes | A reversal of the bill's entry, then a new one |
| A bill is marked paid | The paid entry |
| A bill is marked unpaid | A reversal of the paid entry |
| A paid bill's paid date or total changes | A reversal of the paid entry, then a new one |
| A bill is deleted | A reversal of each of its entries that hasn't been reversed |
| The opening balance is entered | Its entry |
| Its amount or date changes | A reversal, then a new entry |
| It's cleared | A reversal |

  The opening balance's events are `set`, when it's entered or changed, a change to zero included, and `removed`, when it's cleared.

  A save posts only what changes an entry's date, accounts or amounts. A bill's supplier, number, due date or notes, or a company setting other than the opening balance, post nothing. Each entry of a bill is judged on its own, so a new category leaves the paid entry as it is.
- **J5.** An entry is posted in the same transaction as the change that causes it, so a record never exists without its entry, or an entry without its record. A save that's refused or fails posts nothing.
- **J6.** Each entry records:

| What | Values |
|---|---|
| The record it came from | Its type, `invoice`, `payment`, `bill` or `opening_balance`, and its id. A payment's entry keeps its invoice's id too |
| What the entry records | `invoice`, `payment`, `bill`, `bill_payment` or `opening_balance` |
| The event that posted it | `issued`, `voided`, `recorded`, `deleted`, `added`, `changed`, `marked_paid`, `marked_unpaid`, `set` or `removed` |
| A description, as things were when it was posted | "Invoice INV-0042", "Payment on INV-0042", "Bill 4471 from Northwind Software" or "Opening balance" |
| Who made the change, and when it was posted | The person from the token, and the time |
| What it reverses | The entry it cancels, on a reversing entry only |

  The description means an entry can still be named after its record is deleted. A reversal keeps the description of the entry it cancels.
- **J7.** **The books catch up with the records** as the backend starts, after the migrations and before it answers anything, and at the end of `npm run seed` and `npm run empty`. Whatever the records call for and the books lack is posted, and an entry that no longer matches its record is reversed. This is how records from before the books, and the sample data, get their entries. A void invoice with no entries gets its entry and the reversal. Each entry it posts has the event a save would give it: `issued`, `recorded`, `added`, `marked_paid` or `set`. An entry it replaces, and the new one, are `changed`, or `set` for the opening balance. An entry it reverses for a record that's gone is `deleted`, or `removed` for the opening balance, and `marked_unpaid` for a bill that's no longer paid. With nothing to catch up, nothing is written.
- **J8.** An entry posted by catching up is put down to whoever the record says: the invoice's `issued_by`, and `voided_by` for its reversal, the payment's `created_by`, the bill's `created_by`, its `updated_by` for the paid entry, and the settings' `updated_by` for the opening balance. A record from before sign-in puts down nobody. What happened to a record before the books, such as an earlier amount or a deleted payment, leaves no entry.
- **J9.** These are always true, on the sample data and after every kind of change:
  - Every entry balances.
  - The books as a whole balance: all the debits equal all the credits.
  - Receivable equals what's owed on all issued invoices (V3).
  - Payable equals the total of the unpaid bills.

## What the reports will read

- **J10.** The backend gives, through [the API](backend.md#api):
  - Every account's balance at the end of a given date, counting the entries dated up to and including it. A balance is positive on the side that raises it in J1.
  - Each account's debits, credits and net change in each month, by the entries' dates.
  - The entries behind a figure: all of them, or those touching one account, between two dates. Each names the invoice, payment or bill it came from, or the opening balance, and says whether that record has been deleted.
- **J11.** The ledger's Cash and the dashboard's cash today (Y16) are the same when nothing was paid before the opening balance's date, as in the sample data. Money paid before that date is in the books, on the day it was paid, and the cash flow leaves it out (Y9), so then the two differ.

## Screens

### Accounting

- **J12.** Accounting is the last section in the top bar, after Bills ([Shell](shell.md#shell)). It has four pages, each with its own address:

| Page | Address | What it says |
|---|---|---|
| Profit and loss | `/accounting/profit-and-loss` | This report is coming soon. It will show revenue, expenses by category and the profit or loss for each month. |
| Balance sheet | `/accounting/balance-sheet` | This report is coming soon. It will show what the business owns, what it owes and the owner's equity on a date you choose. |
| Journal | `/accounting/journal` | This report is coming soon. It will list every journal entry with its date, accounts and amounts, and link to the invoice, payment or bill it came from. |
| Aged balances | `/accounting/aged-balances` | This report is coming soon. It will show what customers owe and what the business owes suppliers, grouped by how late each amount is. |

The top bar's Accounting link opens `/accounting`, which goes on to Profit and loss, replacing the address, so Back leaves the section. The link stays current on all four pages.

Each page has the heading "Accounting", with links to the four pages beside it, in the order above. The current page's link is a pill in the panel color with semibold ink, and the others are in ink, taking the panel color under the pointer. Sea Green stays with the top bar's current section. Under the header, one panel holds the page's name as a section heading, then its two sentences, centered, in muted ink. The browser's tab has the page's name, such as "Journal | Accountable". The pages read nothing from the backend, and follow the theme (L3).
