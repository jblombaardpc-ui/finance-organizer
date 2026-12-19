---
name: dashboard
description: >
  Build or refresh a one-page HTML finance dashboard across the user's sets of
  books. Use when they say "build my dashboard", "finance dashboard", "refresh
  the dashboard", "give me an overview page", or want a single visual page of
  balances, income vs expenses, and payments due. Read-only on the ledgers;
  output is a self-contained HTML file that opens in any browser.
---

# Finance dashboard

Read `.finance-organizer/config.yaml` first (backend, currency, sets, modules). If there's no config, run **finance-onboard**.

## What it produces

One offline HTML file (default `Dashboard.html` in the working folder) with, per set of books: KPI cards (income / expenses / net for the current fiscal year, assets, liabilities), a monthly income-vs-expenses chart with a net line, income by stream, expenses by category, and a balances table. If `modules.bill_reminders` is on and a tracker exists, a **Payments due** section is included; if `modules.related_party` is on, a cross-set **related-party & shareholder positions** table is added. Charts use Chart.js from a CDN (internet needed only when viewing).

## Procedure

1. **Dependencies:** `pyyaml`, plus `beancount` on the Beancount backend. Check they import; if not, ask before installing (`../../references/environment.md`).
2. **Confirm scope** only if the user asks for something narrower than all sets; default is every set with a `ledger_main`.
3. **Generate:**
   `${CLAUDE_PLUGIN_ROOT}/scripts/build_dashboard.py --config .finance-organizer/config.yaml [--sets id1,id2] [--out Dashboard.html]`
   The script resolves paths relative to the working folder, skips sets without a ledger (listed in the header), and never writes to the books.
4. **Sanity-check before presenting:** open the ledger totals the script printed nothing about — spot-check at least net-FYTD per set against the **reports** skill (or a quick bean-query) once, especially the first time. Don't publish numbers you haven't tied out.
5. **Present the file** and give a two-or-three-line plain-English summary of what stands out (net income, biggest movers, upcoming payments). Don't restate every chart.
6. **Offer a refresh cadence** (e.g. weekly, or after each month is booked) via the user's scheduler if they haven't set one up. The regeneration command is identical — the file is simply overwritten.

## Backend notes

- **Beancount:** full dashboard (balances come from the ledger; the current fiscal year is derived from each set's `fiscal_year_end`).
- **Simple ledger:** monthly cash in/out and category totals only — no balance sheet. Say so rather than leaving the user wondering where balances went.

## Notes

This is reporting, not advice. If numbers look wrong, the fix belongs in the ledger (book-entries), never in the dashboard. Propose remembering reusable preferences (default sets, output path/name, cadence) via the learn protocol (`references/learning.md`). If `modules.brand_output` is on and the user wants a client-facing look, hand the styling request to **brand-output**.
