# Ledger backend: Beancount (recommended)

Plain-text, auditable double-entry. Works for any number of sets of books.

## Setup (onboarding does this once)

1. Install: check `python3 -c "import beancount"` first; if it's missing, **ask the user** before `python3 -m pip install beancount` (add `--break-system-packages` only if pip refuses). Provides `bean-check`. If it can't be installed, follow `environment.md`.
2. Scaffold a starter ledger per set: `scripts/init_beancount.py --config .finance-organizer/config.yaml --set <set-id> --out "<set folder>/Beancount"`. This writes `main.beancount` (options + includes), `accounts.beancount` (open directives for the config's mapped accounts + the overlap accounts + an `Income:`/`Expenses:` account per the accountant's chart from `prior_financials.chart_of_accounts`, or `Uncategorized` roots if none were provided), and `opening.beancount` (opening balances placeholder to fill from statements).
3. Validate: `bean-check "<set folder>/Beancount/main.beancount"`. If `bean-check` isn't on PATH (pip often puts it in `~/.local/bin`), call it by full path, or validate version-proof with:
   `python3 -c "import sys; from beancount import loader; e,err,_=loader.load_file('<main>'); print(len(err),'errors'); [print(x) for x in err[:10]]; sys.exit(1 if err else 0)"`

## Structure

- `main.beancount` — options (`operating_currency` = config currency; Fava fiscal-year-end = the set's FYE) and `include`s.
- `accounts.beancount` — `open` directives.
- Monthly files `fyYYYY-MM.beancount` (business sets follow the FYE; personal sets follow the calendar year), each `include`d in `main.beancount`.

## Booking conventions

- Reconcile each account by its statement cycle; a month-end `balance` assertion equals the statement close (diff $0.00).
- Book card / line-of-credit payments and cash-advances-to-bank **once, from the bank side** — skip the matching line on the card/LOC statement.
- **Overlap:** owner-paid business costs (or business-paid personal costs) post to the config's `overlap.shareholder_loan_account` / `overlap.due_from_business_account` rather than an expense/income line. Also log business spend on personal cards in `overlap.personal_card_expense_doc`.
- **Tax:** follow the user's jurisdiction — the pattern differs. **Tax-inclusive** regimes (Canadian GST/HST, VAT: the tax is inside the price) split the tax **out of** revenue into a liability (e.g. `Liabilities:Tax:Collected`) at the configured rate. **Tax-exclusive** regimes (US sales tax: added on top of the price, and often not collected on services at all) book the collected tax **on top** as the liability — never carve it out of revenue. `config.tax` is **guidance for you, not machine-read** — no script applies the rate automatically; when in doubt, record what the user says and flag the treatment for their accountant. Leave input-tax credits/deductions for the accountant unless told otherwise.
- **Source-document links:** a material, flagged, or unusual transaction carries `document: "<path relative to the Beancount folder>"` metadata (extra files as `document-2:` …) pointing at its filed source document. `scripts/build_source_document_index.py` turns those into a per-month index for the accountant (in the set's `Reports/`) and fails loudly on any link in the ledger whose file has moved or sits outside the set's folder, or on a ledger that doesn't load. Keep links relative so the ledger stays valid wherever the working folder lives.
- **Related-party advances vs invoices:** unbilled contributions / emergency transfers to a related party are recoverable advances (a `due from` asset), never an expense; only the party's numbered invoices are expenses. See the **related-party** skill.
- Categories: keep them stable; reuse what's in `accounts.beancount` and `memory.md`. If the user provided prior-year accountant statements at onboarding (`config.prior_financials`), the scaffold has already opened an `Income:`/`Expenses:` account per the accountant's category — **book to those names** so reports tie out against prior-year comparatives. Propose any genuinely new category via the learn protocol before relying on it.

## Autonomy & validation

Book entries you're confident about, then run `bean-check` (must pass, assertions intact). If it can't run at all, report **LEDGER NOT VALIDATED** per `environment.md`; never call an unchecked ledger clean. **Stop and ask** on anything ambiguous (business vs personal, unmatched transfer, unknown account/vendor, or anything that would move a reconciled figure) — or use the **flag-expense** skill to annotate without rebooking.
