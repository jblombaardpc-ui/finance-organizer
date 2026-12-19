---
name: bill-reminders
description: >
  Track recurring statement due dates and minimum payments, and put reminders on the
  user's calendar ahead of each. Use when the user says "track my payment due dates",
  "remind me when bills are due", "when are my cards/loans due", "set up bill
  reminders", or after new statements are filed. Reads the latest statement per
  credit/loan account, extracts the due date + minimum payment + balance, maintains a
  Payments Due tracker, and creates calendar reminders (lead time configurable;
  manual accounts say "pay", pre-authorized accounts say "ensure funds"), and checks
  that each recent due date was actually paid (PAID / UNDERPAID / MISSED / UNVERIFIED).
  Also use for "did I miss a payment", "was my card paid". Enabled when
  config.modules.bill_reminders is true. Distinct from payment-plan, which schedules
  paying down a one-off batch of invoices.
---

# Bill reminders — recurring due dates + minimum payments

Read `.finance-organizer/config.yaml` → `bill_reminders` (`lead_days`, `accounts[]`,
`refresh`, optional `tracker_path` and `calendar_id`), the `calendar` block (`provider`,
`id`, `timezone`), and the global `accounts[]` map. Calendar work goes through the user's
connected calendar connector (`~~calendar`) — it works the same for **Google Calendar** or
**Microsoft Outlook / Office 365**; call that connector's create/list/update-event tools
rather than any one provider's API.
Operate on the user's working folder. This is a **read-only** pass over statements — it
never books or moves money; it only reads statements and writes a tracker doc + calendar
events.

## What this is (and isn't)

This tracks **recurring obligations** — the minimum payment and due date that print on
each monthly credit-card / line-of-credit statement, and the fixed instalment on each
loan — and reminds the user ahead of time. It does **not** pay anything, and it is
separate from **payment-plan** (which batches a one-off pile of invoices within a daily
transfer limit). Reminders are the floor (the minimum); most users pay cards in full —
say so in the event so the minimum isn't mistaken for the amount to pay.

## Procedure

1. **Pick the accounts.** From `bill_reminders.accounts[]`, take each account flagged for
   reminders. Each entry references a `last4` from the global account map and carries a
   `mode`:
   - `manual` — revolving cards and lines of credit the user pays by hand → reminder verb **"Pay"**.
   - `auto_debit` — loans / bills on pre-authorized debit → reminder verb **"Ensure funds for"** (the payment happens automatically; the risk is an empty account).
   Two optional fields make the reminder exact:
   - `pay_from`: last 4 of the account the payment comes out of. Name it in every reminder ("Pay in full from 1234"). If it's missing, ask once and offer to save it (learn protocol) rather than re-deriving it each run.
   - `pays`: `full` (the user clears the statement balance) or `minimum`. Default to `full` for revolving cards. **"Pays in full by hand" is not autopay**: only `mode: auto_debit` means the bank pulls the money itself. If unsure which, ask.
   If `accounts[]` is empty, offer to infer a starting list from the global map
   (`role: card` / `loc` → manual; `role: loan` / fixed instalments → auto_debit) and
   confirm it with the user before saving via the **learn** protocol.

2. **Read the latest statement for each.** In that account's statement folder (e.g.
   `<set folder>/Bank Statements/<account name>/`), open the most recent statement PDF and
   extract:
   - revolving cards / LOC → **payment due date**, **minimum payment**, **new balance**;
   - loans → **next payment date** and **fixed payment amount** (from the loan/account-detail
     statement).
   Statement layouts vary by bank, so read the PDF and pull these fields directly rather
   than assuming a fixed format. If the latest statement is older than ~35 days (or
   missing), flag that the data may be stale and that a newer statement should be filed.
   While you have the statement open, look for **warning signs** and flag each one at the
   top of your report: a past-due or overdue amount, a late-payment fee, interest charged
   on a card the user pays in full, a returned or reversed payment, or an over-limit
   charge. Any of these means a previous payment went wrong.

2b. **Check that recent payments were made.** Due dates are only half the job; the other
   half is noticing when one was missed. For every account whose due date fell in the
   last 7 days (or since the last run, if longer), look for the payment on the bank side:
   the `pay_from` account's statement or export, or the ledger if it's booked that far.
   For `auto_debit` accounts, look for the debit itself. Mark each one:
   - **PAID**: a payment on or before the due date of at least the amount owed (the
     statement balance when `pays: full`, otherwise the minimum or fixed payment).
   - **UNDERPAID**: a payment was made but it's below that amount (for `pays: full`, below
     the statement balance means interest will be charged).
   - **MISSED**: nothing found and the bank data covers the due date.
   - **UNVERIFIED**: the bank data you have stops before the due date. Ask the user for a
     current statement or export; never assume a payment is "pending".
   For each MISSED or UNDERPAID account, create a calendar event for **today** titled
   `MISSED: <account> due <Mon D>` (or `UNDERPAID: …`) with the amount still owed and the
   paying account, and list it first in your report. Never mark something PAID on the
   strength of a reminder having been set.

3. **Update the tracker.** Maintain a single "Payments Due" table at
   `bill_reminders.tracker_path` (default `Reports/Payments Due.md` in the **primary set**
   — the first entry in `config.sets_of_books`, per `references/config-schema.md` — or
   a sensible per-set location). One row per account: account, set, balance, minimum / fixed
   payment, due date, mode, pays from, the statement date it came from, and **last payment
   status** (PAID / UNDERPAID / MISSED / UNVERIFIED from step 2b, with the date checked).
   Overwrite the row for an account each time you refresh it. The dashboard shows this
   table and highlights MISSED and UNDERPAID rows.

4. **Create the calendar reminders.** Using the connected calendar connector (`~~calendar` —
   Google Calendar, Microsoft Outlook / Office 365, etc.), on the configured calendar
   (`bill_reminders.calendar_id`, else `calendar.id`; timezone `calendar.timezone`), create
   one event per account, `lead_days` (default 3) **before** the due date, at ~09:00 local time:
   - title: `Pay <account> in full from <pay_from>: due <Mon D>` (manual, `pays: full`), `Pay <account> from <pay_from>: due <Mon D>` (manual, `pays: minimum`), or `Ensure funds in <pay_from>: <account> auto-debit <Mon D>` (auto_debit). Drop the "from" part if `pay_from` isn't known;
   - description: balance, minimum (or fixed) payment, the amount to pay (statement balance when `pays: full`), exact due date, the paying account, the source statement date, and for revolving accounts the note that the minimum is only the floor;
   - event reminders: set a popup/notification the day before and one at the event start, using whatever reminder mechanism the connected calendar connector exposes.
   If a reminder for the same account + due date already exists, update it rather than
   duplicating. Keep events short (15 min) and use the calendar's local timezone.

5. **Keep it current (refresh).** Honour `bill_reminders.refresh`, captured at onboarding:
   - `recurring` — ensure a scheduled task exists that re-runs this skill on
     `bill_reminders.refresh_cron` (e.g. monthly, a few days after statements typically land)
     so due dates never go stale as new statements are filed. Create it if missing.
   - `on_demand` — do nothing extra; the user re-runs the skill (or it runs after file-inbox
     files a new statement).

## Finish

Lead with anything MISSED, UNDERPAID or carrying a warning sign from the statement. Then
report each account's last payment status, the upcoming due dates and amounts, the tracker
path, how many calendar events were created/updated, and the refresh mode. Call out any account whose statement is
stale or missing, and any account in the global map that has no reminder configured yet
(offer to add it via **learn**).
