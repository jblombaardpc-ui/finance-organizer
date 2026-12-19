---
name: brock-claim
description: >
  Maintain a Brock Health PHSP claim form — the official Brock Health Spreadsheet
  Claim Form (GST-5). Use whenever a Brock-eligible out-of-pocket medical or dental
  bill is filed for a user whose PHSP is administered by Brock Health, or when the
  user says "add this to the Brock claim", "update the Brock form", "fill in the
  Brock spreadsheet", "add this to my PHSP claim", or "health spending claim" and
  their config says the plan is with Brock. Only for users whose
  .finance-organizer/config.yaml has claims.provider: brock — for any other (or
  unnamed) provider, the core claims-helper skill applies instead. Adds line items
  to the current claim period's working form and carries the blank template forward
  each period.
---

# Fill the Brock PHSP claim form

Brock Health (https://www.brockhealth.ca/) administers Private Health Services Plans for Canadian incorporated businesses and sole proprietors. The planholder business reimburses its covered employee's out-of-pocket medical/dental expenses tax-free; the business pays the claim total plus a 5% admin fee plus GST on that fee (that's the "GST-5" form). See `${CLAUDE_PLUGIN_ROOT}/references/brock-phsp.md` for the plan primer.

## Config first

Read `.finance-organizer/config.yaml` → the `claims:` block (written by the core **finance-organizer** plugin). **If there is no config, run `finance-onboard` first.** If `claims.provider` is missing or anything other than `brock`, defer to the core **claims-helper** skill — this skill is only for Brock plans.

Core keys used: `plan_name`, `eligible[]`, `ineligible[]`, `admin_fee_pct` (0.05 for Brock), `tax_on_fee_pct` (0.05), `form_path` (with `{period}` placeholder — its directory is the claims folder), `period_end` (`MM-DD`; the plan's claim period ends on the business's fiscal year-end — each business sets its own).

Add-on keys (all optional; documented here, set via onboarding or the **learn** skill):

- `claims.provider: brock` — activates this skill.
- `claims.plan_account` — the Brock plan/account number (used when corresponding with Brock or writing the cheque; the form itself has no account field).
- `claims.company_name` — planholder business name → form header "Business or Company Name" (cell C3).
- `claims.contact_email` — covered employee's email → form header (cell C5).

The covered employee's name (cell C4) usually equals `company.primary_contact`. If any of these values are missing, **ask the user**, then offer to save the answer to the config via the **learn** skill (confirm before saving — never write silently).

## Claim-period working form

At the start of each claim year (or the first time a Brock bill arrives), create a working form:

1. The blank official template is bundled at `${CLAUDE_PLUGIN_ROOT}/templates/Brock-Health-Spreadsheet-Claim-Form-GST-5.xls`.
2. Convert it to a working `.xlsx` copy named for the claim period (substitute `{period}` into `claims.form_path`, e.g. `…/Brock Claim Form - FY2027 (working).xlsx`), in the user's claims folder from the config. The fill script does this in one step (`--template … --out …`, using `soffice --headless` under the hood), and fills the header from `--business` / `--employee` / `--email`.

## Adding line items

Only **eligible, out-of-pocket** amounts (config `eligible[]`): the patient portion **net of any insurance reimbursement** (e.g. what's left after a group-benefits EOB), prescriptions, dental, vision, and services by registered practitioners. Exclude anything in `ineligible[]` (typically cosmetics, gym/fitness) and say what you excluded. If a receipt mixes eligible and ineligible items, claim only the eligible portion.

0. **Pick the right form and patient.** The claim period comes from the **service date**, not the date the receipt was filed or paid: a service on the last day of one period goes on that period's form even if it's filed weeks later (if that form is already submitted, start a continuation form for that period and tell the user). The patient is the person who **received the service**, not whoever's card paid for it; if the receipt doesn't say, ask.
1. **Duplicate rail: never claim the same patient + service date + amount twice.** Check the working form before adding (the script also skips duplicates and prints `SKIP duplicate`), so a re-processed receipt can never claim twice.
2. Add a line per eligible expense:

   ```
   python3 ${CLAUDE_PLUGIN_ROOT}/scripts/fill_brock_claim.py \
       --form "<working form>.xlsx" \
       --item "Patient|YYYY-MM-DD|Description|Amount" [--item "..."]
   ```

   Amounts may include `$` and thousands commas. The form auto-calculates Total Claim (A), Administration Fee (A×5%, B), GST on the fee (B×5%, C), and Total Fee Payable (A+B+C).
3. The form holds rows 8–37. If the script warns the form is full (it exits nonzero), **start a continuation form** from the same template and carry the Total Claim forward per the form's instructions.
4. Report the new Total Claim and Total Fee Payable, plus anything excluded as ineligible or skipped as a duplicate.

## Period rollover

At the end of each claim period (`claims.period_end`):

1. Offer a **submit reminder** — a calendar event ahead of the deadline if a calendar is connected (config `calendar`), otherwise a note/scheduled task. The completed form goes to Brock with all receipts and the planholder's payment.
1b. **When the user says it's submitted**, rename the working form from "(working)" to "(submitted YYYY-MM-DD)" so nothing is ever added to it again, and, if the bill-reminders module is on, add the expected Brock debit (Total Fee Payable) to the Payments Due tracker so its payment check can confirm it cleared.
1c. **Nag on late submissions.** Each time this skill runs, look for a working form whose period ended more than 30 days ago and still says "(working)". If there is one, say so first in your report, with its Total Claim: money is waiting to be reimbursed.
2. Carry a **fresh blank** forward: start the new period's working form from the bundled template. Never keep adding to a submitted form.

## Brock resources

- Current official form: https://www.brockhealth.ca (Forms page — check it if the bundled template looks out of date).
- Eligibility: the "What Is Covered" page on brockhealth.ca; when in doubt, ask the user and suggest they confirm with Brock or their accountant.
