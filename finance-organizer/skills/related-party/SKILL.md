---
name: related-party
description: >
  Track related-party flows and reimbursements between a user's entities. Use when
  the user mentions a related company/person they fund or get funded by, says
  "reimbursement owed", "due from [party]", "we paid [related co]'s bill", or when
  inbox routing finds a payment from one of their accounts to a related party's
  card/account. Enabled when config.modules.related_party is true.
---

# Related-party & reimbursements

Read `.finance-organizer/config.yaml` → `related_parties[]` and `overlap`. This generalizes the pattern where a business funds (or is funded by) a related company/person, and where one entity's money sometimes pays another's bill.

## What to do

1. **Regular flows — advances are loans, invoices are expenses.** Money the user sends a related party comes in two kinds, and they must not be mixed:
   - **Contributions, "top-ups", "emergency funding", "Part N of this month"** — unbilled transfers that keep the related party going. These are **recoverable advances**: book them to a `due from <party>` asset (e.g. `Assets:DueFromRelatedParty:<Party>`), **never to an expense**. They are what the related party owes back.
   - **Numbered invoices from the related party** (rent, overhead, services) and their payments — these are real expenses, booked to the matching expense category.
   Route by the transfer's own message or the document in hand: a numbered invoice → expense; anything described as a contribution / advance / emergency → the due-from asset. **File them apart too:** invoices under the business set's `Expenses/<Party>/`, advances under a separate `Related Party Advances/<Party>/` folder, so year-end can substantiate the receivable without sifting expenses. Confirm the treatment with the user (and their accountant's naming) once, then remember it (learn protocol).
2. **E-transfer payees.** Outgoing Interac / instant transfers usually show **no payee on the bank statement** — only a reference number. Before categorizing one, reconcile it against the bank's e-transfer history (or the user's confirmation e-mails); do not infer the payee from the amount alone.
3. **Misdirected / cross-paid items.** When funds from one of the user's accounts pay a **related party's** card or bill (look up the party's `cards[]` in config), that's a **reimbursement owed**. Do **not** silently rebook it — use the **flag-expense** skill to:
   - annotate the ledger entry, and
   - add a row to `<set folder>/Reports/Reimbursements & Flags.md` (#, date, payer account, party/card, amount, status).
4. **Detection tip.** A recurring "card/LOC payment" debit from the user's account that matches a credit on a related party's card by date+amount is the tell. Confirm with the user before treating it as owed.
5. **Report.** Summarize total owed to/from each related party and what's outstanding.

## Boundaries

Never reclassify reconciled figures on your own — flag and let the user (or their accountant) action it. Propose any new related party or rule for saving via the learn protocol.
