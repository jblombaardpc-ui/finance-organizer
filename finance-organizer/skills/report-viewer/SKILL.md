---
name: report-viewer
description: >
  Give the user the bundled interactive Beancount report viewer — a single
  offline HTML app with Trial Balance, Balance Sheet, Profit & Loss, and a
  Dashboard tab, all drillable to transaction level. Use when they say "report
  viewer", "explore my ledger", "interactive reports", "drill into my numbers",
  "trial balance I can click", or want to browse their books visually rather
  than receive a generated report file. Beancount backend only; read-only.
---

# Interactive report viewer

A self-contained HTML app bundled with this plugin at
`${CLAUDE_PLUGIN_ROOT}/assets/beancount-report-viewer.html`. It parses
Beancount files entirely in the browser — nothing is uploaded anywhere, no
install needed.

## What it does

Four tabs, computed live from whichever ledger is loaded, with From/To date
filters: **Trial Balance** (debit/credit columns, balance check), **Balance
Sheet** (as of the To date, current earnings folded into equity, A = L+E
check), **Profit & Loss** (for the period), and **Dashboard** (KPI cards,
monthly income-vs-expenses chart with net line, income by stream, expenses by
category). Accounts nest and collapse by the account-name hierarchy; every
number, bar, and slice opens a drill-down listing the underlying postings, and
each posting expands to its full transaction.

## Procedure

1. Copy the file from `${CLAUDE_PLUGIN_ROOT}/assets/beancount-report-viewer.html`
   into the user's working folder (keep the name or rename to taste). Don't
   regenerate or edit it — it's a finished app.
2. Tell them how to load their books, in this order of preference:
   - **Chrome / Edge (or any Chromium browser):** open the file, click
     **Connect folder…**, and pick the folder that holds their ledgers. Every
     folder containing a `main.beancount` (searched 4 levels deep) appears in
     the book dropdown, read live from disk each time; the permission is
     remembered (one "Grant folder access" click after a browser restart).
   - **Safari / Firefox:** no folder API — use **Open file…** or drag & drop,
     selecting the main file *and* its included files together.
3. Mention the two caveats: the Dashboard charts load Chart.js from a CDN
   (internet needed once; the tables and KPIs work offline), and the built-in
   parser reads transactions only — it ignores `pad`/`balance` assertions and
   prices, so it's a viewer, not a `bean-check` substitute.

## Fit with the other skills

**reports** writes period statements to files; **dashboard** generates a
config-driven multi-set overview page. This viewer is the ad-hoc explorer: no
config needed, any Beancount file, drill-down to transactions. On the simple
(CSV) backend it doesn't apply — offer **reports**/**dashboard** instead.
