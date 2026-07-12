---
name: claims-helper
description: >
  Maintain a per-period benefit/health claim (e.g. a health-spending account / PHSP).
  Use when a benefit-eligible out-of-pocket bill is filed, or the user says "add this
  to my claim", "update my claim form", "fill in my health spending claim". Adds line
  items to the current period's claim tracker and carries it forward each period.
  Enabled when config.modules.claims_helper is true.
---

# Benefit / health claims helper

Read `.finance-organizer/config.yaml` → `claims` (plan_name, eligible[], ineligible[], admin_fee_pct, tax_on_fee_pct, form_path, period_end).

> Brock Health PHSP users can install the **finance-organizer-brock** add-on plugin, which fills Brock's official claim form (GST-5) directly; when `claims.provider` is `brock`, its `brock-claim` skill takes over from this one.

## Eligibility first

Add only **eligible** out-of-pocket amounts (config `eligible`), e.g. amounts not covered by other insurance, prescriptions, dental, vision. Exclude anything in `ineligible` (e.g. cosmetics, gym) and note what you excluded. If a document mixes both, claim only the eligible portion.

## Procedure

1. Find the current period's tracker at `claims.form_path` (substitute the period). The tracker is **CSV** — `form_path` should be a `.csv`; the script refuses `.xls(x)` paths (the official Brock `.xlsx` form belongs to the brock add-on). If none exists for this period, create it.
2. **Duplicate rail: never claim the same patient + service date + amount twice.** The script skips duplicates already in the tracker (printed as `SKIP duplicate`), so a re-processed receipt can never claim twice — still sanity-check the tracker if a document looks familiar.
3. Add a line per eligible expense with `${CLAUDE_PLUGIN_ROOT}/scripts/claims_tracker.py --tracker "<path>" --item "Patient|YYYY-MM-DD|Description|Amount|Y" --admin-fee-pct <config> --tax-on-fee-pct <config>`. It appends the row and reports Total Claim, admin fee, tax, and total payable. Amounts may include `$`/`€`/`£`, thousands separators, and decimal commas (`1.234,56`); ambiguous formats (e.g. `4.500`) abort loudly rather than guessing.
4. Report the new totals, anything excluded as ineligible, and anything skipped as a duplicate.

## Period rollover

At each new period (config `period_end`), start a fresh tracker for the new period and carry the template/structure forward. Offer to set a reminder to submit before `period_end` (a calendar event or scheduled task). Propose remembering any new eligibility decision via the learn protocol.
