# Environment rules: installs, validation, deletes, schedules

Every skill follows these rules. They exist because real runs broke on each of them.

## Never install without asking

The scripts need a few Python packages (`pyyaml` always; `beancount` on the Beancount backend; `pypdf` for bulk-scan splitting; `openpyxl` for spreadsheet outputs). Before installing any of them:

1. Check first: `python3 -c "import yaml"` (or `beancount`, `pypdf`, `openpyxl`). If it imports, carry on.
2. If it is missing, **ask the user**, naming the package and where it goes ("install `beancount` into this sandbox with pip?"). Install only on a clear yes. On an unattended scheduled run nobody can answer, so don't install: report what is missing and stop the step that needs it.
3. The usual command is `python3 -m pip install <pkg>`; add `--break-system-packages` only if pip refuses with an "externally managed environment" error.
4. If the install fails (many sandboxes, including Cowork's, block the Python package index), don't retry in a loop and don't improvise workarounds. Say so plainly and use the fallbacks below.

## When `bean-check` can't run

Validation fallback order for a Beancount ledger:

1. `bean-check "<main.beancount>"` (full path if it isn't on PATH, e.g. `~/.local/bin/bean-check`).
2. The version-proof loader one-liner in `ledger-beancount.md`.
3. Neither available: finish the booking, then put **`LEDGER NOT VALIDATED`** as the first line of your report, with the reason. Never describe an unvalidated ledger as checked, clean, or balanced. Offer the user the options: approve the install, run the check on another machine, or (for a non-technical user) switch to the simple ledger.

## Deleting files: park, don't delete

Never delete a user's file. Where a skill would remove one (an inbox duplicate, the original of a split bulk scan), **move it to `<inbox>/_to_delete/`** instead, log the move in the rename ledger with action `park` (new_path = the parked path, notes = why), and tell the user the folder can be emptied once they've checked it. This works on unattended runs, where nobody can approve a delete prompt, and in sandboxes that block deletes. Skip `_to_delete/` and `_split/` when listing the inbox.

## Scheduled tasks

When you set up a recurring task (nightly inbox, bill-reminder refresh, monthly reports), make its prompt short: **"Run the finance-organizer <skill> skill."** Don't copy skill steps into the prompt; copied steps drift out of date while the skill gets fixed. On unattended runs, flag anything ambiguous instead of guessing, and never install packages or delete files.
