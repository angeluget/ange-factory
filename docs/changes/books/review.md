## Review of `books` against `main`

Reviewed: the working tree against merge base `872ad25`, 5 commits, 65 files, none uncommitted or untracked. Plan: `docs/changes/books/plan.md`. I ran no app or tests.

Not read: None.

### Important

1. **No sign that `npm run check` has passed, and the end-to-end tests have never run.** `docs/STATUS.md` says `e2e/accounting.spec.ts` and the four updated specs "haven't been run", and the only test runs it mentions are `check:quick`. AGENTS.md requires `npm run check` before work is called finished, and it is success criterion 1. So the ten-section top bar, the changed Tab counts and the new flows are unproven. Run `npm run check` from `/home/runner/work/ange-factory/ange-factory` and record the result. Unconfirmed: it may have been run without being recorded. `/home/runner/work/ange-factory/ange-factory/docs/STATUS.md:1006`. Pass: matches the spec and plan.

### Nits

1. **Some unit tests still take over a second.** The intent requires every one to run in under a second. `STATUS.md` records up to three that don't in some runs (`refuse a 101st line` and two in `test_cli.py`). The owner should accept this or have it fixed. `/home/runner/work/ange-factory/ange-factory/docs/STATUS.md:1018`
2. **Catching up can give the wrong event for a total changed to zero.** A zero entry is filtered out of `wanted`, so it looks like the record is gone. A bill edited to $0 by the old version during the first deploy (W11) is reversed as `deleted`, though the bill still exists. An opening balance changed to 0 that way is reversed as `removed`, where J6 says a change to zero is `set`. `/home/runner/work/ange-factory/ange-factory/backend/accountable/ledger.py:241` and `:290` (J6, J7)
3. **Two catch-up cases have no test.** One is voiding an invoice that already has a live entry, which is what a void on the old version during the deploy would need. The other is replacing a changed opening balance with `set`. `test_records_changed_or_deleted_behind_the_books_back_are_put_right` covers neither. `/home/runner/work/ange-factory/ange-factory/backend/accountable/ledger.py:250` (J7, W11)
4. **One mistyped year makes `/accounting/months` huge.** Bill dates have no upper limit, so a bill dated 9999 gives about 96,000 months of 12 accounts each. That is over a million objects, which could exhaust memory on Render. It follows J10 as written and no page calls it yet. The memory effect is unconfirmed; to check it, add such a bill on a temporary database and call the route. `/home/runner/work/ange-factory/ange-factory/backend/accountable/accounting/router.py:91`
5. **No test holds the top bar to one line at 1680px.** That is where the icons, wider padding and wider search box return, with 14px to spare according to `shell.md`. The one-line test runs only at 1280px; ui-check looked at 1680px by hand. `/home/runner/work/ange-factory/ange-factory/e2e/quality.spec.ts:360` (N1)

### Checked

- **Bugs:** covered posting and reversing on every save path, catching up, the migration, seed and empty, the sample paid dates, the three reads and the frontend routes. Found only nits 2 and 4.
- **Security:** covered the new routes and their sign-in coverage, row-level security on both new tables, and what the entries reply exposes. Found nothing.
- **Matches the spec and plan.md:** covered J1 to J12, W11, N1, Q1 and the intent's success criteria, and the tests behind them. Found the Important item and nits 1, 3 and 5.
- **Described by the spec:** covered the new code, the edited area files, the index and the file tree. Found nothing missing.
- **Follows STANDARDS.md:** covered naming, function size, comments, separation of areas and test brittleness, leaving out style. Found nothing.
