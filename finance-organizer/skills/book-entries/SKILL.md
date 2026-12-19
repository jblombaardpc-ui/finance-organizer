---
name: book-entries
description: >
  Post bookkeeping entries to a finance-organizer user's ledger. Use when they say
  "book [month]", "do my entries", "post these", "reconcile [account]", or after the
  inbox is filed and documents need to hit the books. Reads their config for the
  ledger backend, account map, overlap accounts, and tax profile; books autonomously
  when confident, validates, and asks only when genuinely unsure.
---

# Post ledger entries

Read `.finance-organizer/config.yaml` (and `memory.md`) first. Pick the backend from `config.ledger.backend` and follow the matching reference: `../../references/ledger-beancount.md` or `../../references/ledger-simple.md`. If there's no config, run **finance-onboard** first.

## Procedure

1. **Pick the set + ledger** for the documents in hand (`config.sets_of_books`). Reconcile by statement cycle.
1b. **Verify any bank export before booking from it.** A statement PDF is the source of truth; a CSV/XLSX transaction export is a convenience that has been wrong before (dropped rows, shifted columns, half a month). Before posting from one: (a) if it has a running balance, chain it row-to-row and confirm the implied opening balance equals the prior statement's close; (b) render the file (e.g. LibreOffice → PDF/PNG) and actually look at it — a parse can succeed on a corrupt sheet; (c) for card exports with no balance column, tie the lines to the statement or the bank's transaction alerts. State the result (rows, opening/closing, any chain breaks) in your report.
1c. **E-transfer payees.** Outgoing Interac / instant transfers usually show **no payee** on the statement, only a reference. Reconcile them against the bank's e-transfer history (or confirmation e-mails) before categorizing; never infer the payee from the amount.
1d. **Balance assertions only from closing balances.** Take a `balance` assertion (or a simple-ledger tie-out) from a statement close or a day-boundary balance, never from an online export pulled mid-day, which can include pending items and will break the assertion later.
1e. **Identify the card before booking a card payment.** A payment from the bank to a card goes to that card's liability account only once you've matched it (statement line, last 4 on the bank description, or the card's own statement showing the credit). If you can't tell which card, flag it and ask; never book it to the "presumed" card.
2. **Apply the conventions** for the chosen backend: book card/LOC payments once from the bank side; route overlap to `config.overlap` accounts (and log personal-card business spend); split tax per `config.tax` if registered; reuse stable categories — **prefer the accountant's chart in `config.prior_financials.chart_of_accounts`** (matching prior-year comparatives) over inventing new ones.
3. **Decide autonomously when confident; ask when unsure.** Check the **Standing rulings** section of `memory.md` first: a question the user has already answered is not unsure. Post the entries you're confident about. **Stop and ask** for business-vs-personal ambiguity, unmatched transfers, a new/unknown account or vendor, or anything that would move an already-reconciled figure. For note-don't-rebook items, use **flag-expense**.
4. **Validate.** Beancount: `bean-check <ledger main>` must pass with assertions intact. If no validator can run, follow `../../references/environment.md`: finish, and open your report with **LEDGER NOT VALIDATED** and why. Simple ledger: sanity-check that the period ties to the statement close.
4b. **Link source documents (Beancount).** On a **material, flagged, or unusual** entry whose source document is filed, add a `document:` metadata line under the transaction header with the path RELATIVE to the Beancount folder (`document: "../FY2026/Expenses/Insurance/2026-03-04 Intact 1234.56.pdf"`; further docs as `document-2:` …). Routine small card charges don't need links — the statement supports them. Then, after any change to a ledger that carries links (a new month booked, an entry edited, a file renamed), regenerate that set's index: `${CLAUDE_PLUGIN_ROOT}/scripts/build_source_document_index.py --config .finance-organizer/config.yaml --set <id> --period <FYYYYY|YYYY>`. It writes `<set folder>/Reports/<period> Source Document Index.md` (`--pdf` for PDF), checks **every** `document:` link in the whole ledger (not just the period), and **exits non-zero listing each path that no longer exists on disk or points outside the set's folder** — fix the links before finishing. It also refuses to run on a ledger that doesn't load, so it can never overwrite a good index with an empty one.
5. **Learn.** Propose any new category/account/mapping for saving (learn protocol) before relying on it next time. Avoid double-booking re-dropped docs — check the rename ledger for the same date + vendor + amount first.

## Finish

Report what you booked, the validation result, and anything flagged or held for the user.
