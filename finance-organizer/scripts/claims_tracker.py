#!/usr/bin/env python3
"""Maintain a per-period benefit/health claim tracker (CSV) and report totals.

Usage:
  claims_tracker.py --tracker "Claims/claim-2026.csv" \
      --item "Patient|YYYY-MM-DD|Description|Amount|Y" [--item "..."] \
      [--admin-fee-pct 0.05] [--tax-on-fee-pct 0.05]

Each --item is  Patient|ServiceDate|Description|Amount|Eligible(Y/N; default Y).
Appends rows (creating the header if needed), then reports cumulative totals for the
period: Total Claim (eligible only), admin fee, tax on fee, and Total Payable.
The tracker is CSV — pass a .csv path (for the Brock .xlsx claim form use the
finance-organizer-brock add-on instead).

Duplicate guard: an item whose patient + service date + amount already appears in the
tracker is skipped (printed as "SKIP duplicate"), so a re-processed receipt never
claims twice. Dates are validated and normalized to ISO before comparing, so
"2026-5-1" and "2026-05-01" count as the same date. Amounts tolerate $/EUR/GBP symbols, thousands
separators, and decimal commas ("1.234,56") — ambiguous formats abort loudly; fees are rounded half-up to match spreadsheet ROUND() behaviour.
"""
import argparse, csv, datetime, os, re, sys
from decimal import Decimal, ROUND_HALF_UP

HEADER = ["date", "patient", "description", "amount", "eligible", "notes"]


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


def ensure_trailing_newline(path):
    """A hand-edited CSV may lack a final newline; appending would merge rows."""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as f:
            f.seek(-1, 2)
            if f.read(1) not in (b"\n", b"\r"):
                with open(path, "a") as g:
                    g.write("\n")


def norm_date(v):
    """Normalize a YYYY-M-D-ish string to an ISO date string, or None."""
    try:
        y, m, d = (int(x) for x in str(v).strip()[:10].split("-"))
        return datetime.date(y, m, d).isoformat()
    except Exception:
        return None


def half_up(x):
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def dup_key(patient, sdate, amount):
    try:
        amt = f"{parse_amount(amount):.2f}"
    except (TypeError, ValueError):
        amt = str(amount).strip()
    return (str(patient).strip().lower(), norm_date(sdate) or str(sdate).strip(), amt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracker", required=True)
    ap.add_argument("--item", action="append", default=[])
    ap.add_argument("--admin-fee-pct", type=float, default=0.0, dest="admin")
    ap.add_argument("--tax-on-fee-pct", type=float, default=0.0, dest="tax")
    a = ap.parse_args()

    if a.tracker.lower().endswith((".xls", ".xlsx")):
        sys.exit("claims_tracker.py writes a CSV tracker — pass a .csv path. "
                 "(For the Brock Health .xlsx claim form, use the finance-organizer-brock "
                 "add-on's fill_brock_claim.py instead.)")

    # Existing rows (patient + date + amount) for the duplicate guard
    existing = set()
    if os.path.exists(a.tracker):
        with open(a.tracker, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                existing.add(dup_key(row.get("patient", ""), row.get("date", ""),
                                     row.get("amount", "")))

    # Validate ALL items first so a bad one can't leave a partial append.
    rows = []
    skipped = 0
    for it in a.item:
        parts = [p.strip() for p in it.split("|")]
        if len(parts) < 4:
            sys.exit(f"Bad --item (need Patient|Date|Desc|Amount[|Y/N]): {it}")
        if len(parts) > 5:
            sys.exit(f"Too many '|' fields in --item: {it}\n"
                     "  '|' is the field separator — remove it from the description "
                     "(use a dash or 'and' instead).")
        patient, sdate, desc, amt = parts[0], parts[1], parts[2], parts[3]
        iso = norm_date(sdate)
        if not iso:
            sys.exit(f"Bad date in --item (YYYY-MM-DD): {sdate}")
        elig = (parts[4].upper()[:1] if len(parts) > 4 and parts[4].strip() else "Y")
        try:
            amt = parse_amount(amt)
        except ValueError:
            sys.exit(f"Bad amount in --item: {parts[3]}")
        key = dup_key(patient, iso, amt)
        if key in existing:
            print(f"SKIP duplicate: {patient} | {iso} | {amt:.2f} — already in the tracker")
            skipped += 1
            continue
        existing.add(key)
        rows.append([iso, patient, desc, f"{amt:.2f}", elig, ""])

    d = os.path.dirname(a.tracker)
    if d:
        os.makedirs(d, exist_ok=True)
    need_header = not os.path.exists(a.tracker) or os.path.getsize(a.tracker) == 0
    ensure_trailing_newline(a.tracker)
    with open(a.tracker, "a", newline="") as f:
        w = csv.writer(f)
        if need_header:
            w.writerow(HEADER)
        for row in rows:
            w.writerow(row)

    # cumulative totals over eligible rows
    total = 0.0
    excluded = 0.0
    unparsed = 0
    with open(a.tracker, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            try:
                amt = parse_amount(row["amount"])
            except (ValueError, KeyError, TypeError):
                unparsed += 1
                continue
            # blank eligible flag defaults to Y (eligible), matching the --item default
            if (row.get("eligible") or "").strip().upper()[:1] in ("", "Y"):
                total += amt
            else:
                excluded += amt
    # products computed in Decimal so exact half-cents round like Excel ROUND()
    fee = float((Decimal(f"{total:.2f}") * Decimal(str(a.admin)))
                .quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    tax = float((Decimal(f"{fee:.2f}") * Decimal(str(a.tax)))
                .quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    payable = half_up(total + fee + tax)
    print(f"tracker: {os.path.basename(a.tracker)} (+{len(rows)} line(s)"
          + (f", {skipped} duplicate(s) skipped" if skipped else "") + ")")
    print(f"Total Claim (eligible): {total:.2f} | Admin fee: {fee:.2f} | Tax on fee: {tax:.2f} | Total Payable: {payable:.2f}")
    if excluded:
        print(f"(excluded as ineligible: {excluded:.2f})")
    if unparsed:
        print(f"WARNING: {unparsed} tracker row(s) had an unparseable amount and are NOT in the totals — fix them.")


if __name__ == "__main__":
    main()
