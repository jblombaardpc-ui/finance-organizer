# Ledger backend: simple (spreadsheet / CSV)

For users who don't want plain-text double-entry. One transactions ledger per set of books, easy to hand to an accountant at year-end.

## Structure

One file per set: `<set folder>/Ledger/<set-id>-ledger.csv` (plain CSV — the reports script reads CSV only; keep any spreadsheet copy as an export of this file). Columns:

`date, description, account, category, money_in, money_out, set, notes`

- `account` — the bank/card it touched (match a name in `config.accounts`).
- `category` — income or expense category (keep a consistent list; propose new ones via the learn protocol).
- `money_in` / `money_out` — one of them per row (keeps it readable for non-accountants).
- `notes` — anything useful (invoice #, tax portion, etc.).

Optionally keep a second tab/file `balances.csv` (`account, as_of, statement_close`) to reconcile against statements.

## Number & file formats (read this if your locale uses decimal commas)

- The ledger is a **comma-delimited** CSV. If your amounts use **decimal commas** (`1.234,56` — German/French/etc. locales), the amount fields MUST be quoted (`"1.234,56"`) or written in plain digits (`1234.56`) — an unquoted decimal comma splits the row and the reports script will skip it (with a warning).
- Semicolon-delimited bank exports are NOT this ledger's format — convert them (or re-export comma-delimited + quoted) before appending.
- Reports render totals in English number format (`1,234.56`) regardless of locale.

## "Booking"

- Append a categorized row per transaction. Reconcile monthly: the running total per account should match the statement close on `balances.csv`.
- **Overlap:** when one set pays another's cost, categorize it as `Due to/from <other set>` rather than a normal expense/income — that mirrors the shareholder-loan idea (owner's draw, for a sole proprietor) without double-entry.
- **Tax:** if registered, add a `tax_portion` note (or column) so totals can be split at filing time.

## Validation

There's no `bean-check`, so sanity-check instead: each month's `money_in - money_out` plus opening equals the statement close; flag anything that doesn't tie. Use **flag-expense** for items to revisit. Offer the user a Beancount upgrade later if they outgrow this.
