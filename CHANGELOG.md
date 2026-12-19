# Changelog

All notable changes to the finance-organizer plugin are recorded here.
This project uses [semantic versioning](https://semver.org/).

## [0.10.0 / finance-organizer-brock 0.1.5] - 2026-12-19

Safety and payment-checking release, from a review of the plugin against lessons learned in daily use of the private fork (2026-09 to 2026-12).

### Added
- **`references/environment.md`**, read by every skill: never install a Python package without asking (and never on an unattended run); a validation fallback order ending in **LEDGER NOT VALIDATED** so a run can never claim a clean check it didn't do; park files instead of deleting them; keep scheduled-task prompts to "Run the finance-organizer <skill> skill."
- **bill-reminders: posted-payment check.** For each due date in the last 7 days the skill now looks for the payment on the bank side and marks it PAID, UNDERPAID, MISSED (same-day calendar event, top of the report) or UNVERIFIED (asks for a current statement; never assumes "pending"). It also flags past-due amounts, late fees, interest on a paid-in-full card and returned payments on each new statement. The tracker gains "pays from" and "last payment status" columns.
- **bill-reminders config:** optional `pay_from` (last 4 of the paying account, named in every reminder) and `pays: full | minimum` per account. "Pays in full by hand" is spelled out as different from autopay.
- **Dashboard:** MISSED and UNDERPAID rows in the Payments due table are highlighted.
- **book-entries:** balance assertions only from statement closes or day-boundary balances (1d); identify the card before booking a card payment, never "presumed" (1e); check Standing rulings before asking.
- **learn / learning.md:** a "Standing rulings" section in `memory.md`, so the same question is never asked twice.
- **sync-financials:** skip draft invoices and report an unchanged draft once, not every run.
- **brock-claim (0.1.5):** claim period follows the service date; the patient is the person who received the service, not the card holder; rename the form "(submitted <date>)" on submission and add the expected Brock debit to the Payments Due tracker; nag when a period ended more than 30 days ago and its form is still "(working)".

### Changed
- **Files are never deleted.** file-inbox, `dedup_check.py` and `split_scan.py` now move duplicates and split originals to `<inbox>/_to_delete/` and log them with the new action `park` (accepted by `repair_rename_ledger.py`). Unattended nightly runs can't answer a delete prompt, and some sandboxes block deletes.
- **Onboarding, dashboard, book-entries, flag-expense and ledger-beancount** no longer run `pip install` on their own; they check the package imports and ask first, and onboarding offers the simple ledger if Beancount can't be installed.
- The dashboard pins Chart.js 4.5.1 (`dist/chart.umd.js`) with a subresource-integrity hash, matching the report viewer.
- The Brock add-on's manifest description is shorter (334 characters, was 487 against a 500 limit).

### Fixed
- A `build_dashboard.py` usage example carried the author's own set ids; now `business,personal`.

### Tests
- New: park-not-delete (park rows pass repair, dedup points at `_to_delete/`, no skill deletes); no skill runs pip unasked; manifest descriptions <= 450 characters and marketplace version matches core; dashboard alert rows and Chart.js SRI.

## [0.9.0] — 2026-09-02

Upstreamed from six weeks of daily use of the private jbl-finance fork (2026-07-12 → 2026-09-01); lands on top of 0.7.0 (dashboard) and 0.8.0 (report viewer). Every item here was a real defect or a rule learned the hard way on live books.

### Added
- **`scripts/repair_rename_ledger.py`** — realigns hand-appended rename-ledger rows whose values sit in the wrong columns (they make `dedup_check.py` silently blind to the files they record). Recognises five malformed layouts, only ever *moves* a value between columns, refuses any row whose action and shape disagree, dry-runs by default, writes a `.bak-<timestamp>` before `--apply`, and exits non-zero while any row is still unrepaired. Wired into `file-inbox` and `conventions.md` ("never hand-append a ledger line").
- **Source-document links + `scripts/build_source_document_index.py`** — material/flagged/unusual Beancount entries may carry `document:` / `document-N:` metadata (paths relative to the Beancount folder; transaction- or posting-level) pointing at the filed source document. The script builds a per-month index (Markdown, or PDF with `--pdf` + reportlab; `--out x.pdf` implies `--pdf`) for one set and period into the set's `Reports/`, checks every link in the **whole** ledger, and **exits 1 listing each link whose file is missing on disk or resolves outside the set's folder** — so a renamed file can never silently detach from its entry. A ledger that does not load is refused (exit 1) rather than indexed as empty; all ledger text is XML-escaped before it reaches the PDF renderer; entries with no posting in the operating currency are counted and footnoted. Wired into `book-entries` (step 4b), `reports` (step 3b) and `ledger-beancount.md`.
- **`reports.py --allow-partial`** — see Changed.
- **Related-party rule: advances are loans, invoices are expenses.** Unbilled contributions / "top-ups" / "emergency funding" to a related party book to a `due from <party>` asset, never an expense; only the party's numbered invoices are expenses. Filed apart too: `Related Party Advances/<Party>/` vs `Expenses/<Party>/`. In the `related-party` skill, `conventions.md` and `ledger-beancount.md`.
- **Booking hygiene in `book-entries`:** (1b) verify a bank CSV/XLSX export before booking from it — chain the running balance to the prior statement close, render it and look, tie card exports to the statement; (1c) reconcile outgoing e-transfers against the bank's e-transfer history because statements omit the payee. The e-transfer rule is repeated in `related-party`.

### Changed
- **`reports.py` now refuses a period that runs past the last complete calendar month** (e.g. `--period 2026` asked in September). A half-booked month — spread accruals in, income not yet in — reads as a genuine loss and the reader cannot tell. Pass `--allow-partial` to include it explicitly; the report is then stamped **PARTIAL** in its header and on stderr. Periods ending on or before the last complete month are unaffected. The `reports` skill documents the rule.

### Fixed
- `repair_rename_ledger.py` (new here, but fixed relative to the fork it came from): only the S6a layout branch had the note-vs-path structural guard, so in the S6b and S4b layouts a row with a note in the `new_path` slot was filed with the note as a path. All three branches now refuse a note-like `new_path` (and S6b, like S6a, refuses a *delete* action that carries a real path). ISO-8601 `T` timestamps are accepted. The fork was re-synced so the two copies are byte-identical.
- `init_folders.py` now scaffolds `Related Party Advances/<Party>/` for each configured related party when the module is on, so the advances-vs-invoices filing split has somewhere to land.

### Tests
- New regression tests: partial-period refusal / `--allow-partial` stamping; source-document index (good link, posting-level link, broken link → exit 1, out-of-period broken link still → exit 1, link outside the set folder → exit 1, unloadable ledger → exit 1, `&`/`<` in a narration survives `--pdf`); rename-ledger repair (S6a/S6b/S4a/S9 realignment, S4b/S6b note-as-path refusal, non-zero exit on failures).
- A pre-release hostile review (fresh-eyes agent, live adversarial runs) found the PDF escaping, S4b, empty-index-on-bad-ledger and period-scoped-integrity defects above; all are fixed and tested here.
## [0.8.0] — 2026-07-20

Interactive report viewer release.

### Added
- `report-viewer` skill + `assets/beancount-report-viewer.html`: a single self-contained HTML app (no install, nothing uploaded) with **Trial Balance**, **Balance Sheet**, **P&L**, and **Dashboard** tabs computed in the browser from any Beancount file. Accounts nest/collapse by the account hierarchy; From/To date filters; every number, bar, and doughnut slice drills down to the underlying postings, and each posting expands to its full transaction. In Chromium browsers (Chrome/Edge) a **Connect folder…** button uses the File System Access API to read ledgers live from disk — every folder containing a `main.beancount` (4 levels deep) becomes a book in the dropdown, with the permission persisted; Safari/Firefox fall back to Open file…/drag-drop (select the main file plus its includes). Includes are resolved automatically. Dashboard charts use Chart.js from a CDN (internet needed only for the charts); balance checks (Dr=Cr, A=L+E) shown inline. The viewer's parser reads transactions only (ignores `pad`/`balance`/prices) — a viewer, not a `bean-check` substitute.

### Changed
- Repackaged: `finance-organizer-0.8.0.plugin` (0.7.0 package removed; finance-organizer-brock stays at 0.1.4). No script changes.

## [0.7.0] — 2026-07-19

Dashboard release.

### Added
- `dashboard` skill: builds a one-page, self-contained HTML finance dashboard across the configured sets of books — per-set KPI cards (income/expenses/net for the current fiscal year, assets, liabilities), monthly income-vs-expenses chart with net line, income by stream, expenses by category, and a balances table. Adds a **Payments due** section (parsed from the bill-reminders tracker) when `modules.bill_reminders` is on, and a cross-set **related-party & shareholder positions** table when `modules.related_party` is on. Read-only on the ledgers; regenerate on demand or on a schedule (the output file is simply overwritten).
- `scripts/build_dashboard.py`: config-driven generator (`--config`, optional `--sets`, `--out`). Beancount backend gets the full dashboard; simple backend gets monthly cash in/out + category totals with an explicit "balances need Beancount" note. Derives each set's fiscal-year window from its `fiscal_year_end`, skips (and lists) sets without a `ledger_main`, escapes all user-derived strings, and skips non-operating-currency postings. Charts via Chart.js CDN — internet needed only when viewing. Uses the shared `clean_money` parser (byte-identical fifth copy) and `utf-8-sig` CSV reads per the v0.6.2–0.6.4 hardening; unparseable simple-ledger amounts are skipped with a warning rather than guessed.
- `EXPLAINER.md`: dashboard added to the architecture diagram and the skills table (13 skills).

### Changed
- Repackaged: `finance-organizer-0.7.0.plugin` (0.6.4 package removed; finance-organizer-brock stays at 0.1.4).

## [0.6.4 / finance-organizer-brock 0.1.4] — 2026-07-12

Hardening from v0.6.3's own pre-release hostile diff review (the review that cleared the release also found four edge defects; they missed the published commit and ship here).

### Fixed
- The euro branch of `clean_money` now validates dot-thousands grouping (garbled `"12.34,56"` previously parsed silently as 1234.56 — the mirror image of the anglo guard that v0.6.3 added; all four script copies stay byte-identical).
- `+`-prefixed amounts (`+1,234.56`) parse again — v0.6.3's guard regexes rejected them with a misleading "bad grouping" error.
- Payment-plan invoices with an unrecognized date format (e.g. `05/02/2026`) now sort LAST and are flagged "verify" — the raw-string fallback let them sort ahead of every ISO date, quietly distorting oldest-first packing.
- `init_beancount.py` warns when two chart categories collide into one account after accent simplification (Café/Cafe) instead of silently merging them.

### Verified (same review)
- Fee rounding fuzz-tested over 1M cases against exact Decimal arithmetic (0 mismatches); FY bounds gap/overlap-free across leap years 2022–2030; both `.plugin` packages byte-identical to source.

### Changed
- Repackaged: `finance-organizer-0.6.4.plugin`, `finance-organizer-brock-0.1.4.plugin` (0.6.3/0.1.3 packages removed).

## [0.6.3 / finance-organizer-brock 0.1.3] — 2026-07-12

Second same-day audit-fix release: a fresh 4-lens audit of v0.6.2 (fresh-eyes script testing, hostile review of the v0.6.2 diff itself, docs consistency, German-freelancer first-run simulation) found the v0.6.2 money-parsing fix stopped one directory short, plus boundary bugs in the new code.

### Fixed — silent wrong money (HIGH)
- **The claims scripts now parse locale money too.** `claims_tracker.py` and the Brock filler still had the old anglo-only `parse_amount`, so `"119,00"` was stored as **11900** and `"1.234,56"` as **1.23** — on the official Brock form and in the generic tracker. There is now ONE `clean_money` (byte-identical in all four scripts) handling $/EUR/GBP, NBSP/space grouping, decimal commas, and accounting negatives.
- **Ambiguous formats abort loudly instead of guessing:** dot-grouped `"4.500"` (thousands or 3 decimals?) and bad grouping like `"1,2345"` now raise instead of silently parsing 1000x off.
- **Unquoted decimal-comma CSV amounts are caught:** a row with more fields than the header (the `4.500,00`-split-by-the-CSV-parser trap) aborts `build_payment_plan.py` with a quote-your-amounts message and is counted+reported by `reports.py` instead of silently corrupting figures.

### Fixed — new-code boundary bugs from v0.6.2 (MED)
- The two "identical" money parsers had already diverged at birth: `reports.py` stripped a duplicated plain space instead of the intended NBSP (invisible-character typo) and sign-flipped `"(-45.00)"` to +45. Both gone — the shared `clean_money` uses explicit `\u00a0` escapes.
- Fee rounding multiplied floats before Decimal, so exact half-cents still rounded down vs the Brock form's Excel `ROUND()` (2.30 → fee 0.11 vs the form's 0.12). Products are now computed in Decimal end-to-end (tracker + Brock filler).
- The FY-end clamp applied to ANY day-28+ fiscal year end, silently moving an 04-28 FYE to Apr 30. Now the day is exact, clamped down only when the month is shorter (write `02-29` for a last-day-of-February FYE).
- `build_payment_plan.py` sorted dates as raw strings, so `2026-5-2` packed after `2026-12-01`; dates are ISO-normalized for sorting.
- Appending to a hand-edited CSV lacking a final newline merged the new row into the previous one (claims tracker AND rename ledger — the merged claim vanished from totals and dedup reported NEW). Both scripts now ensure a trailing newline before appending.

### Fixed — rough edges (LOW)
- Onboarding's account-role question (and EXPLAINER's) now includes `loan` / `mortgage`, so the v0.6.2 liability scaffolding is reachable via the documented flow.
- EXPLAINER no longer promises a balance sheet on the simple backend (two spots).
- `reports.py --period 2026-13` exits cleanly instead of a traceback; quarter validated 1-4.
- `split_scan.py --info` no longer crashes on a zero-page PDF.
- `init_beancount.py` transliterates accents (Geschäftskonto → `Geschaftskonto`, ß → ss) instead of splitting account names at every umlaut.
- `config-schema.md` claims block points at the add-on keys (plan_account/company_name/contact_email); `ledger-simple.md` + payment-plan skill document the quote-your-decimal-commas rule; claims-helper wording matches the new parser.

### Known limitation (documented, not fixed)
- Report/plan outputs render numbers in English format (`1,234.56`) regardless of locale; noted in `ledger-simple.md`.

### Changed
- Repackaged: `finance-organizer-0.6.3.plugin`, `finance-organizer-brock-0.1.3.plugin` (0.6.2/0.1.2 removed).

## [0.6.2 / finance-organizer-brock 0.1.2] — 2026-07-12

Audit-fix release for the 2026-07-12 from-scratch audit (three independent audit passes with live adversarial testing). Theme: messy real-world input now fails **loudly** instead of producing silently wrong numbers.

### Fixed — silent wrong money (HIGH)
- **Excel BOM:** every CSV read now uses `encoding="utf-8-sig"` (`reports.py`, `build_payment_plan.py`, `claims_tracker.py`, `dedup_check.py`). Previously a ledger/invoice CSV saved as Excel "CSV UTF-8" corrupted the first column name, making the simple-backend report print all zeros and payment plans lose every invoice number — silently.
- **Locale money parsing:** `reports.py num()` and `build_payment_plan.py cents()` now handle decimal commas (`"1.234,56"`), €/£ symbols, and accounting negatives (`"(45.00)"`), and abort loudly on unparseable amounts. Previously `"1.234,56"` silently became **$1.23**.

### Fixed — guards & contracts (MED)
- **`claims_tracker.py` duplicate guard now normalizes dates** (`2026-5-1` == `2026-05-01`) and validates item dates, matching the Brock filler; previously a re-formatted date double-claimed. Also: blank eligible flag now defaults to **Y** (a trailing `|` no longer silently zeroes a claim), the cumulative-totals pass tolerates `$`/comma amounts and **warns** about unparseable rows, fees round half-up like the form's Excel `ROUND()`, and the script **refuses `.xls(x)` tracker paths** (the generic tracker is CSV; the official Brock form belongs to the add-on).
- **`config.example.yaml`:** `claims.form_path` is now a `.csv` (was an `.xlsx` fed to the CSV-only tracker); documented `claims.provider` (with `brock` add-on activation); the `spouse` set got its missing `ledger_main`; `ledger.beancount_main` replaced by a note (reserved — no script reads it, also marked in the schema); sole-proprietor owner's-draw guidance added to `overlap`.
- **`claims.provider` is now documented end-to-end** (config-schema, example, and a new onboarding question "who administers the plan?"), so the Brock add-on can actually activate from a normal onboarding.
- **`reports.py`:** skipped rows (unparseable date or amount) are now **counted and reported** in the output and on stderr instead of silently excluded; added fiscal-year periods (`--period FY2026` uses the set's `fiscal_year_end`).
- **`build_payment_plan.py`:** the daily-limit packing now counts only **outbound (positive)** amounts, credit/negative lines are flagged "confirm netting" (table + warnings + stderr), and missing amounts are flagged "no amount — verify" (symmetric with the no-date flag).
- **Tax guidance de-Canada'd:** `ledger-beancount.md` now distinguishes tax-inclusive (GST/VAT) from tax-exclusive (US sales tax) booking and states that `config.tax` is guidance-only (no script applies the rate).

### Fixed — rough edges (LOW)
- `init_beancount.py`: `role: loan` / `mortgage` scaffold as **liabilities** (previously any unknown role silently became `Assets:Bank`; unknown roles now print a note); schema role list updated.
- `append_rename_ledger.py`: header is written when the ledger file is missing **or empty** (a 0-byte ledger no longer produces headerless rows that break dedup_check).
- `dedup_check.py`: short/hand-mangled ledger rows no longer crash the check (`basename(None)` TypeError).
- `split_scan.py --info`: the suggested `--ranges` example is now valid for PDFs under 4 pages (previously suggested `4-3` for a 3-page scan).
- `finance-organizer-brock/scripts/fill_brock_claim.py`: printed totals round half-up to match the form's Excel `ROUND()` (was Python banker's rounding — 1¢ off on exact half-cents).
- Docs: README module list includes sync-financials; the reports row no longer promises a balance sheet on the simple backend; payment-plan and reports skills document `--currency`, credit flags, and FY periods.

### Changed
- Repackaged: `finance-organizer-0.6.2.plugin`, `finance-organizer-brock-0.1.2.plugin` (0.6.1/0.1.1 packages removed).
- NOTE for jbl-finance sync: `split_scan.py` changed (the --info example fix) — the byte-identical twin in jbl-finance must be re-synced before its `check_drift.sh` passes.

## [0.6.1 / finance-organizer-brock 0.1.1] — 2026-07-12

Drift-fix release: back-ports the 2026-07-01 payment-plan hardening (which had landed only in the private variant) and closes the duplicate-claim gap in the generic claims tracker.

### Fixed
- `build_payment_plan.py`: invoices with a **missing/empty date now sort LAST** and are flagged "no date — verify" (in the table, a warnings section, and on stderr) — previously an empty date sorted *first*, silently scheduling an unverified invoice on day 1. All money math moved from binary floats to **integer cents** (`Decimal`-parsed, `$`/comma-tolerant), so a day can no longer be mis-packed by a float epsilon. Added an explicit end-of-plan **over-limit warning block** listing any single invoice above the daily limit (it cannot be sent as one transfer). `--limit`/`--currency`/`--skip-weekends` behaviour unchanged.
- `claims_tracker.py`: **duplicate guard** — an item whose patient + service date + amount already appears in the tracker is skipped (`SKIP duplicate`), so a re-processed receipt can never claim twice (matching the guard the Brock add-on and form filler already had). Amounts now tolerate `$`/comma formatting. The summary line reports lines actually added + duplicates skipped.
- `finance-organizer-brock/scripts/fill_brock_claim.py`: the openpyxl install hint now includes `--break-system-packages` (matching every other script's error message).

### Changed
- `skills/claims-helper/SKILL.md`: documents the duplicate rail and the duplicates-skipped reporting.
- Repackaged plugin files: `finance-organizer-0.6.1.plugin`, `finance-organizer-brock-0.1.1.plugin` (old 0.6.0 / 0.1.0 packages removed); README references updated.

## [finance-organizer-brock 0.1.0] — 2026-07-03

First release of the **finance-organizer-brock** add-on plugin (new sibling plugin in this marketplace; requires the core finance-organizer plugin).

### Added
- `brock-claim` skill: maintains the official **Brock Health Spreadsheet Claim Form (GST-5)** for Brock Health PHSP users — reads the shared `.finance-organizer/config.yaml` `claims:` block and activates when `claims.provider: brock` (otherwise the core `claims-helper` applies). New optional config keys documented: `claims.provider`, `claims.plan_account`, `claims.company_name`, `claims.contact_email`.
- `scripts/fill_brock_claim.py`: fills the form's header and line-item rows (8–37); guards against duplicate patient+date+amount items, warns and exits nonzero when the form is full (start a continuation form), and parses `$`/comma-formatted amounts. All header fields and paths are CLI arguments — nothing user-specific is baked in.
- `templates/Brock-Health-Spreadsheet-Claim-Form-GST-5.xls`: Brock's blank public claim form, bundled so each claim period can start from a fresh working copy (converted to `.xlsx` via LibreOffice).
- `references/brock-phsp.md`: short factual primer on Brock PHSPs (no premiums, 5% admin fee + GST, tax treatment, claim-period concept) with a "not tax advice" note.
- Packaged plugin file `finance-organizer-brock-0.1.0.plugin` at the repo root; registered in `.claude-plugin/marketplace.json`.

### Changed (core plugin docs only)
- `finance-organizer/skills/claims-helper/SKILL.md` now notes that Brock Health users can install the add-on for direct form-filling; repo README and EXPLAINER mention the add-on.

## [0.6.0] — 2026-07-01

Audit-fix release: script correctness, doc accuracy, and packaging.

### Fixed
- `append_rename_ledger.py` now logs the md5 for `delete`/`dedupe-delete` rows too (when the file still exists at logging time — log before deleting); previously those rows always got a blank md5, weakening duplicate detection for re-downloaded files.
- `reports.py` no longer silently falls back to the global `ledger.beancount_main` when a set has no `ledger_main` — it now exits with a clear "add one under sets_of_books" error, so a report can never be built from the wrong entity's ledger.
- `reports.py` simple backend tolerates formatted amounts (`"1,200"`, `"$45.00"`) via the same `num()` cleaner used by `build_payment_plan.py`; `references/ledger-simple.md` now documents the simple ledger as **CSV-only** (the `.xlsx` mention is gone).
- `claims_tracker.py` validates **all** `--item` arguments before writing any rows, so a bad item can no longer leave a partial append in the tracker.
- `init_beancount.py` escapes double quotes (and backslashes) in the set label used in `option "title" "…"`.
- `init_folders.py` now matches `references/conventions.md`: business sets get a top-level `Receipts/` folder (previously `Expenses/Receipts`), and when the config has an `overlap` section it creates `overlap.personal_card_expense_copies_dir` plus its `Candidates (pending review)/` subfolder that file-inbox relies on.
- `references/ledger-beancount.md`: the fallback Python validator one-liner was broken (`from beancount import loader,sys` → ImportError); replaced with a tested working one-liner that also exits non-zero on errors.
- `skills/bill-reminders/SKILL.md` no longer uses Google-specific `overrideReminders` wording — event reminders are described provider-neutrally.
- `skills/finance-onboard/SKILL.md`: the ledger step now says `pip install beancount --break-system-packages` (matching every script's error message), and the prior-financials step notes that set folders are scaffolded later in step 4 (create `Reports/` early if needed).

### Changed
- **Breaking (script):** `build_payment_plan.py --limit` is now **required** (the `6000` default is gone) so the daily limit always comes from `config.payment_plan.daily_limit`; added an optional `--skip-weekends` flag that shifts Sat/Sun payment dates to the next Monday.
- `references/config-schema.md`: defined the **primary set** (the first entry in `sets_of_books`, used for default tracker paths); marked `filing.rename_ledger_per_set`, `accounts[].owner`, and `integrations.bank_feed` as **reserved — not yet read by any skill**.
- `skills/flag-expense/SKILL.md` gained the standard "if there's no config, run finance-onboard first" line the other core skills have.
- Docs: `EXPLAINER.md` now includes **bill-reminders** in the architecture diagram, the skills table (12 skills), and the trimmed config example; `finance-organizer/README.md` dependencies list `pyyaml` (required by the config-driven scripts) and `pypdf` (required by `split_scan.py`); install wording unified to "Settings → Capabilities → Plugins"; `.plugin` references point at the actual packaged file.

### Added
- Packaged plugin file `finance-organizer-0.6.0.plugin` at the repo root (zip of the `finance-organizer/` directory, excluding `__pycache__`/`.DS_Store`).
- Repo-root `.gitignore` (`__pycache__/`, `*.pyc`, `.DS_Store`, …).

## [0.5.0] — 2026-06-29

### Added
- **Prior-year financials in onboarding.** `finance-onboard` now offers to take audited / accountant-prepared statements from previous years. They're used as context and to **lock the chart of accounts to the accountant's category names**, so new entries and reports line up with prior-year comparatives.
- New optional `prior_financials` block in the config (per set of books): `statements` paths, `accountant`, `years`, and a `chart_of_accounts` of income/expense category names. Documented in `references/config-schema.md` with a worked example in `references/config.example.yaml`.
- `init_beancount.py` seeds an `Income:`/`Expenses:` account for each category in `prior_financials.chart_of_accounts` (falling back to `Uncategorized` when none are provided).
- Booking guidance updated (`book-entries`, `conventions.md`, `ledger-beancount.md`) to prefer the accountant's chart.

### Fixed
- Scripts (`init_folders`, `init_beancount`, `reports`) now open the config with a context manager instead of leaking the file handle.
- `config_get.py` prints YAML-style `true`/`false` for booleans (and an empty line for null) so shell callers can compare values reliably.
- `claims_tracker.py` now errors clearly when an `--item` contains extra `|` separators instead of silently mis-parsing the row.

## [0.4.0] and earlier

Initial onboarding-driven release: interview → per-user config; Finance Inbox filing; configurable ledger (Beancount or simple); optional related-party, claims, payment-plan, bill-reminders, brand-output, and integrations modules. (Predates this changelog.)
