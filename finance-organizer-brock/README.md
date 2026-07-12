# finance-organizer-brock

An **add-on** to the [finance-organizer](../finance-organizer/) plugin for users whose Private Health Services Plan (PHSP) is administered by **Brock Health** (https://www.brockhealth.ca). Where the core `claims-helper` skill keeps a generic per-period claims tracker, this add-on fills **the official Brock Health Spreadsheet Claim Form (GST-5)** directly — the bundled blank template is the real form, so what you maintain during the year is what you submit.

## Requires

- The **finance-organizer** plugin (this add-on reads the same `.finance-organizer/config.yaml`; run its `finance-onboard` first).
- `openpyxl` (`pip install openpyxl --break-system-packages`) and LibreOffice (`soffice`) for the one-time `.xls` → `.xlsx` template conversion each period.

## What it does

- **brock-claim** skill: starts a working claim form for each claim period from the bundled blank template, fills the header (business name, covered employee, email) from your config, and adds eligible out-of-pocket medical/dental line items via `scripts/fill_brock_claim.py`.
- Guards: never claims the same **patient + date + amount** twice (duplicate skip), warns and exits nonzero when the form is full (rows 8–37 → start a continuation form), and parses `$`/comma-formatted amounts.
- At period end: offers a submit reminder (calendar if connected) and carries a fresh blank forward.
- `references/brock-phsp.md`: a short factual primer on how a Brock PHSP works.

## Install

Install **finance-organizer** first, then this add-on, either from this marketplace (Settings → Capabilities → Plugins → the marketplace → enable `finance-organizer-brock`) or from the packaged `finance-organizer-brock-0.1.4.plugin` file at the repo root.

## Quick start

1. Run onboarding (`"set up my finances"`) if you haven't, enabling the claims module.
2. Tell the assistant your plan is with Brock — it sets `claims.provider: brock` plus `claims.plan_account`, `claims.company_name`, and `claims.contact_email` in your config (asking for anything it doesn't know, and confirming before saving).
3. File a medical or dental receipt, or say **"add this to the Brock claim"** — the skill creates/updates the period's working form and reports the running Total Claim and Total Fee Payable.
4. At your period end (`claims.period_end`), submit the form to Brock with receipts and payment, and let the skill start a fresh one.

## License

MIT, same as the core plugin. The bundled template is Brock Health's own blank public claim form — check their Forms page for the current version.
