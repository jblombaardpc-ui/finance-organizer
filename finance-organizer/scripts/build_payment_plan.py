#!/usr/bin/env python3
"""Batch invoices into a <=daily-limit payment plan and write a Markdown table.

Usage:
  build_payment_plan.py --invoices invoices.(csv|json) --limit <daily limit> \
      [--currency CAD] [--start-date YYYY-MM-DD] [--skip-weekends] \
      [--out plan.md] [--batch-name "May 2026 (Batch 3)"]

--limit is required — take it from config.payment_plan.daily_limit (no default,
so a wrong hardcoded limit can never slip through).
--currency prefixes amounts (take it from config.company.locality.currency);
without it amounts show a bare "$".
CSV/JSON fields per invoice: invoice, date (YYYY-MM-DD), description, amount, [gst].
Packing is greedy oldest-first: as many invoices as fit under the daily limit go on
one day; an invoice larger than the limit gets its own day (flagged). Invoices with
a missing/empty date sort LAST and are flagged "no date — verify" — never first, so
an unverified invoice is never scheduled ahead of dated ones. An invoice with a
missing/empty amount is flagged "no amount — verify". NEGATIVE amounts (credit
notes) are listed and flagged but do NOT relax the daily limit: the limit check
counts only outbound (positive) amounts, since a credit may not be nettable against
that same day's payments. Dates are assigned consecutively from --start-date
(--skip-weekends shifts any Sat/Sun payment date to the next Monday).
All money math is done in integer cents. Amount parsing handles $/€/£ symbols,
thousands separators, decimal commas ("1.234,56"), and accounting negatives
("(45.00)"); an unparseable amount aborts with an error rather than guessing.
"""
import argparse, csv, json, os, datetime, re, sys
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation


def load(path):
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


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


def cents(x, what=""):
    """Parse a money value into integer cents; abort loudly on garbage."""
    try:
        s = clean_money(x) or "0"
        return int((Decimal(s) * 100).to_integral_value(rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError) as e:
        sys.exit(f"ERROR: unparseable amount {x!r}" + (f" for {what}" if what else "")
                 + f" — {e if isinstance(e, ValueError) else 'fix the invoice data'} "
                 + "(expected e.g. 1234.56, $1,234.56, 1.234,56 or (45.00)).")


def norm_date_key(s):
    """ISO-normalized date for SORTING (2026-5-2 == 2026-05-02); None if unparseable."""
    try:
        y, m, d = (int(x) for x in str(s).strip()[:10].split("-"))
        return datetime.date(y, m, d).isoformat()
    except Exception:
        return None


def money(c):
    return f"{Decimal(c) / 100:,.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--invoices", required=True)
    ap.add_argument("--limit", required=True,
                    help="daily transfer limit (from config.payment_plan.daily_limit)")
    ap.add_argument("--currency", default="",
                    help="currency label, e.g. CAD (from config.company.locality.currency); default bare $")
    ap.add_argument("--start-date", dest="start", default=datetime.date.today().isoformat())
    ap.add_argument("--skip-weekends", action="store_true", dest="skip_weekends",
                    help="shift payment dates that land on Sat/Sun to the next Monday")
    ap.add_argument("--out", default="")
    ap.add_argument("--batch-name", dest="batch", default="")
    a = ap.parse_args()

    limit_c = cents(a.limit, "--limit")
    inv = load(a.invoices)
    if not inv:
        sys.exit("no invoices found in " + a.invoices)
    if any(None in r for r in inv if isinstance(r, dict)):
        sys.exit("ERROR: some CSV rows have more fields than the header — usually an UNQUOTED "
                 "decimal-comma amount (e.g. 4.500,00) split by the comma. Quote the amount "
                 'fields ("4.500,00") or use plain digits (4500.00), then re-run.')
    for r in inv:
        r["no_amount"] = not str(r.get("amount") if r.get("amount") is not None else "").strip()
        r["amount_c"] = cents(r.get("amount"), f"invoice {r.get('invoice', '?')}")
        r["gst_c"] = cents(r.get("gst"), f"invoice {r.get('invoice', '?')} gst") if r.get("gst") else 0
        r["bad_date"] = bool((r.get("date") or "").strip()) and norm_date_key(r.get("date")) is None
    # oldest first (dates ISO-normalized for sorting, so 2026-5-2 packs in May, not
    # after December); invoices with a missing/empty date sort LAST (flagged below)
    # unrecognized date formats sort LAST with the empty ones (and get flagged) —
    # a raw-string fallback would let "05/02/2026" sort ahead of every ISO date
    inv.sort(key=lambda r: (not (r.get("date") or "").strip() or r["bad_date"],
                            norm_date_key(r.get("date")) or (r.get("date") or "").strip(),
                            str(r.get("invoice", ""))))

    # Greedy packing. The limit check counts only OUTBOUND (positive) cents, so a
    # credit note never lets a day's real transfers exceed the limit.
    days, cur, curpos = [], [], 0
    for r in inv:
        pos = max(r["amount_c"], 0)
        if cur and curpos + pos > limit_c:
            days.append(cur); cur, curpos = [], 0
        cur.append(r); curpos += pos
    if cur:
        days.append(cur)

    y, m, d = (int(x) for x in a.start.split("-"))
    cd = datetime.date(y, m, d)
    sym = (a.currency + " ") if a.currency else "$"

    def next_pay_date(dt):
        if a.skip_weekends:
            while dt.weekday() >= 5:  # 5=Sat, 6=Sun
                dt += datetime.timedelta(days=1)
        return dt

    cd = next_pay_date(cd)

    title = f"Payment Plan - {a.batch}" if a.batch else "Payment Plan"
    out = [f"# {title}\n",
           f"_Daily limit {sym}{money(limit_c)}. {len(inv)} invoice(s) over {len(days)} day(s)._\n"]
    running = grand = 0
    for i, grp in enumerate(days, 1):
        dtot = sum(r["amount_c"] for r in grp)
        dpos = sum(max(r["amount_c"], 0) for r in grp)
        grand += dtot; running += dtot
        over = "  (exceeds daily limit)" if dpos > limit_c else ""
        out.append(f"\n## Day {i} - {cd.isoformat()} - {sym}{money(dtot)}{over}\n")
        out.append("| Invoice | Date | Description | Amount |")
        out.append("|---|---|---|---:|")
        for r in grp:
            dstr = (r.get("date") or "").strip() or "no date — verify"
            note = ""
            if r["amount_c"] < 0:
                note = " (credit — confirm netting)"
            elif r["no_amount"]:
                note = " (no amount — verify)"
            out.append(f"| {r.get('invoice','')} | {dstr} | "
                       f"{r.get('description','')}{note} | {sym}{money(r['amount_c'])} |")
        out.append(f"| | | **Day total** | **{sym}{money(dtot)}** |")
        if dtot != dpos:
            out.append(f"| | | Day outbound (positive only) | {sym}{money(dpos)} |")
        out.append(f"| | | Running total | {sym}{money(running)} |")
        cd = next_pay_date(cd + datetime.timedelta(days=1))

    gst = sum(r["gst_c"] for r in inv)
    out.append(f"\n**Grand total: {sym}{money(grand)}**" + (f" (incl. tax {sym}{money(gst)})" if gst else ""))

    oversize = [r for r in inv if r["amount_c"] > limit_c]
    credits = [r for r in inv if r["amount_c"] < 0]
    noamount = [r for r in inv if r["no_amount"]]
    nodate = [r for r in inv if not (r.get("date") or "").strip()]
    baddate = [r for r in inv if r["bad_date"]]
    if oversize:
        out.append("")
        out.append(f"**{len(oversize)} invoice(s) exceed the {sym}{money(limit_c)} daily limit** — "
                   "each gets its own day and cannot be sent as a single transfer; "
                   "split across days or use another payment method:")
        for r in oversize:
            out.append(f"- {r.get('invoice','')} ({(r.get('date') or 'no date — verify')}): "
                       f"{sym}{money(r['amount_c'])}")
    if credits:
        out.append("")
        out.append(f"**{len(credits)} credit / negative line(s)** — confirm with the payee how each "
                   "credit is applied (netted against which invoice); the daily-limit packing counts "
                   "only outbound (positive) amounts:")
        for r in credits:
            out.append(f"- {r.get('invoice','')}: {sym}{money(r['amount_c'])}")
    if noamount:
        out.append("")
        out.append(f"**{len(noamount)} invoice(s) have no amount — verify** before paying: "
                   + ", ".join(str(r.get("invoice", "?")) for r in noamount))
    if nodate:
        out.append("")
        out.append(f"**{len(nodate)} invoice(s) have no date — verify** before paying "
                   "(scheduled last): " + ", ".join(str(r.get("invoice", "?")) for r in nodate))
    if baddate:
        out.append("")
        out.append(f"**{len(baddate)} invoice(s) have an unrecognized date format — verify** "
                   "(scheduled last; use YYYY-MM-DD): "
                   + ", ".join(f"{r.get('invoice', '?')} ({r.get('date')})" for r in baddate))
    text = "\n".join(out) + "\n"

    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        with open(a.out, "w") as f:
            f.write(text)
        print("wrote", a.out)
    print(f"{len(inv)} invoice(s) -> {len(days)} day(s); grand total {sym}{money(grand)}")
    for r in oversize:
        print(f"WARNING: invoice {r.get('invoice','?')} ({sym}{money(r['amount_c'])}) exceeds the "
              f"{sym}{money(limit_c)} daily limit — needs its own day / alternate method")
    for r in credits:
        print(f"WARNING: invoice {r.get('invoice','?')} is a credit ({sym}{money(r['amount_c'])}) — "
              "confirm netting with the payee")
    for r in noamount:
        print(f"WARNING: invoice {r.get('invoice','?')} has no amount — verify")
    for r in nodate:
        print(f"WARNING: invoice {r.get('invoice','?')} has no date — verify (scheduled last)")
    for r in baddate:
        print(f"WARNING: invoice {r.get('invoice','?')} date {r.get('date')!r} not YYYY-MM-DD — "
              "verify (scheduled last)")


if __name__ == "__main__":
    main()
