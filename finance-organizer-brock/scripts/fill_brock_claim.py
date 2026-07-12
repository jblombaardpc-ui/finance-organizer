#!/usr/bin/env python3
"""Add expense line(s) to a Brock Health PHSP claim workbook (or start one from the template).

Append to the current working form (common case):
  fill_brock_claim.py --form ".../Brock Claim Form - FY2027 (working).xlsx" \
      --item "Pat Doe|2027-05-15|Prescription (Rx)|40.55" [--item "..."]

Start a fresh form from the bundled blank .xls template (needs libreoffice/soffice):
  fill_brock_claim.py --template ".../templates/Brock-Health-Spreadsheet-Claim-Form-GST-5.xls" \
      --out ".../Brock Claim Form - FY2027 (working).xlsx" \
      --business "Acme Widgets Ltd." --employee "Pat Doe" \
      --email "pat@example.com" --item "..."

Each --item is  Patient|ServiceDate(YYYY-MM-DD)|Description|Amount.
Header inputs are C3 (business/company name) / C4 (covered employee) / C5 (employee
email); pass them via --business / --employee / --email — nothing is baked in. Line
items go in rows 8-37 (Patient, Service Date, Description, Amount). Totals A / 5%
admin fee / GST on the fee / Total Fee Payable are live formulas on the form and
recompute when opened in Excel.

Duplicate guard: an item whose patient + service date + amount already appears in
rows 8-37 is skipped (printed as "SKIP duplicate"), so a re-processed receipt never
claims twice. If items don't fit in the remaining rows, the script warns loudly and
exits nonzero — start a continuation form.
"""
import argparse, os, re, sys, subprocess, datetime, shutil
from decimal import Decimal, ROUND_HALF_UP

CUR = "_(\\$* #,##0.00_);_(\\$* \\(#,##0.00\\);_(\\$* \\-??_);_(@_)"


def half_up(x):
    """Round half-up like the form's Excel ROUND(), not Python's banker's rounding."""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def clean_money(x):
    """Normalize a money string: $/€/£ symbols, NBSP/space grouping, thousands
    separators, decimal commas ("1.234,56"), accounting negatives ("(45.00)").
    Raises ValueError on ambiguous/garbled formats (e.g. dot-grouped "4.500" or
    bad grouping "1,2345") instead of silently guessing a wrong magnitude."""
    s = str(x if x is not None else "").strip()
    neg = s.startswith("(") and s.endswith(")")
    if neg:
        s = s[1:-1].strip()
    for ch in ("$", "\u20ac", "\u00a3", "\u00a0", " "):
        s = s.replace(ch, "")
    if s.startswith("+"):
        s = s[1:]
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):   # 1.234,56 — comma is the decimal point
            if not re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", s):
                raise ValueError(f"ambiguous amount {x!r} — bad thousands grouping; reformat it")
            s = s.replace(".", "").replace(",", ".")
        else:                              # 1,234.56 — comma is thousands
            if not re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
                raise ValueError(f"ambiguous amount {x!r} — bad thousands grouping; reformat it")
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        if s.count(",") == 1 and len(tail) in (1, 2) and tail.isdigit():
            s = head + "." + tail          # 1234,56 — decimal comma
        else:
            if not re.fullmatch(r"-?\d{1,3}(,\d{3})+", s):
                raise ValueError(f"ambiguous amount {x!r} — bad thousands grouping; reformat it")
            s = s.replace(",", "")         # 1,234 / 1,234,567 — thousands
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        raise ValueError(f"ambiguous amount {x!r} — dot-grouped thousands or a 3-decimal value? "
                         "Quote/reformat it (e.g. 4500.00 or \"4.500,00\")")
    if neg:
        if s.startswith("-"):
            s = s[1:]
        s = "-" + s
    return s


def parse_amount(s):
    """Parse money into a float via clean_money; ValueError on garbage/empty."""
    v = clean_money(s)
    if v == "":
        raise ValueError("empty amount")
    return float(v)


def norm_date(v):
    """Normalize a cell/string value to a datetime.date (or None)."""
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    try:
        y, m, d = (int(x) for x in str(v).strip()[:10].split("-"))
        return datetime.date(y, m, d)
    except Exception:
        return None


def soffice_convert(src, outdir):
    for exe in ("soffice", "libreoffice"):
        if shutil.which(exe):
            subprocess.run([exe, "--headless", "--convert-to", "xlsx", "--outdir", outdir, src],
                           check=True, capture_output=True)
            return os.path.join(outdir, os.path.splitext(os.path.basename(src))[0] + ".xlsx")
    return None


def main():
    try:
        import openpyxl
    except ImportError:
        sys.exit("openpyxl is required: pip install openpyxl --break-system-packages")

    ap = argparse.ArgumentParser()
    ap.add_argument("--form", help="Existing working .xlsx claim form to append to")
    ap.add_argument("--template", help="Blank .xls template (used with --out to start a fresh form)")
    ap.add_argument("--out", help="Path for the new working .xlsx form")
    ap.add_argument("--business", help="Business or company name (form cell C3)")
    ap.add_argument("--employee", help="Name of covered employee (form cell C4)")
    ap.add_argument("--email", help="Employee email address (form cell C5)")
    ap.add_argument("--item", action="append", default=[],
                    help="Patient|ServiceDate(YYYY-MM-DD)|Description|Amount (repeatable)")
    a = ap.parse_args()

    form = a.form
    if not form:
        if not (a.template and a.out):
            sys.exit("Provide --form, or --template and --out.")
        converted = soffice_convert(a.template, os.path.dirname(a.out) or ".")
        if not converted:
            sys.exit("Need libreoffice/soffice to convert the .xls template; "
                     "otherwise copy an existing working .xlsx and pass --form.")
        os.replace(converted, a.out)
        form = a.out

    wb = openpyxl.load_workbook(form)
    ws = wb.active
    if a.business is not None:
        ws["C3"] = a.business
    if a.employee is not None:
        ws["C4"] = a.employee
    if a.email is not None:
        ws["C5"] = a.email

    # Existing rows 8-37 (patient + date + amount) for the duplicate guard
    existing = set()
    for r in range(8, 38):
        p = ws.cell(row=r, column=1).value
        if not p:
            continue
        av = ws.cell(row=r, column=4).value
        try:
            av = round(parse_amount(av), 2)
        except (TypeError, ValueError):
            av = None
        existing.add((str(p).strip().lower(), norm_date(ws.cell(row=r, column=2).value), av))

    # Parse + validate items, skipping any already on the form
    to_add = []
    for it in a.item:
        parts = [p.strip() for p in it.split("|")]
        if len(parts) != 4:
            sys.exit(f"Bad --item (need Patient|Date|Desc|Amount): {it}")
        patient, sdate, desc, amt = parts
        try:
            y, m, d = (int(x) for x in sdate.split("-"))
            dval = datetime.date(y, m, d)
        except Exception:
            sys.exit(f"Bad date in --item (YYYY-MM-DD): {sdate}")
        try:
            amt_f = parse_amount(amt)
        except ValueError:
            sys.exit(f"Bad amount in --item: {amt}")
        key = (patient.strip().lower(), dval, round(amt_f, 2))
        if key in existing:
            print(f"SKIP duplicate: {patient} | {dval} | {amt_f:.2f} — already on the form")
            continue
        existing.add(key)
        to_add.append((patient, dval, desc, amt_f))

    row = 8
    added = 0
    for patient, dval, desc, amt_f in to_add:
        while row <= 37 and ws.cell(row=row, column=1).value:
            row += 1
        if row > 37:
            break
        ws.cell(row=row, column=1, value=patient)
        c = ws.cell(row=row, column=2, value=dval)
        c.number_format = "yyyy-mm-dd"
        ws.cell(row=row, column=3, value=desc)
        d4 = ws.cell(row=row, column=4, value=amt_f)
        d4.number_format = CUR
        row += 1
        added += 1
    not_added = len(to_add) - added

    wb.save(form)

    amts = []
    ws2 = openpyxl.load_workbook(form).active
    for r in range(8, 38):
        v = ws2.cell(row=r, column=4).value
        if isinstance(v, (int, float)):
            amts.append(float(v))
    A = half_up(sum(amts))
    # products in Decimal so exact half-cents round like the form's Excel ROUND()
    B = float((Decimal(f"{A:.2f}") * Decimal("0.05")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    C = float((Decimal(f"{B:.2f}") * Decimal("0.05")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    T = half_up(A + B + C)
    print(f"added {added} line(s) to {os.path.basename(form)}")
    print(f"Total Claim (A): {A:.2f} | Admin 5% (B): {B:.2f} | GST (C): {C:.2f} | Total Fee Payable: {T:.2f}")
    if not_added:
        print(f"WARNING: {not_added} item(s) NOT added — form full (rows 8–37); "
              "start a continuation form")
        sys.exit(1)


if __name__ == "__main__":
    main()
