#!/usr/bin/env python3
"""Batch invoices into a <=daily-limit payment plan and write a Markdown table.

Usage:
  build_payment_plan.py --invoices invoices.(csv|json) --limit <daily limit> \
      [--currency CAD] [--start-date YYYY-MM-DD] [--skip-weekends] \
      [--out plan.md] [--batch-name "May 2026 (Batch 3)"]

--limit is required — take it from config.payment_plan.daily_limit (no default,
so a wrong hardcoded limit can never slip through).
CSV/JSON fields per invoice: invoice, date (YYYY-MM-DD), description, amount, [gst].
Packing is greedy oldest-first: as many invoices as fit under the daily limit go on
one day; an invoice larger than the limit gets its own day (flagged). Invoices with
a missing/empty date sort LAST and are flagged "no date — verify" — never first, so
an unverified invoice is never scheduled ahead of dated ones. Dates are assigned
consecutively from --start-date (--skip-weekends shifts any Sat/Sun payment date to
the next Monday); adjust in the saved plan if needed.
All money math is done in integer cents.
"""
import argparse, csv, json, os, datetime, sys
from decimal import Decimal, ROUND_HALF_UP


def load(path):
    if path.lower().endswith(".json"):
        with open(path) as f:
            return json.load(f)
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def cents(x):
    """Parse a money value ('$1,234.56', 1234.56, '') into integer cents."""
    s = str(x if x is not None else "").replace("$", "").replace(",", "").strip() or "0"
    return int((Decimal(s) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def money(c):
    return f"{Decimal(c) / 100:,.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--invoices", required=True)
    ap.add_argument("--limit", required=True,
                    help="daily transfer limit (from config.payment_plan.daily_limit)")
    ap.add_argument("--currency", default="")
    ap.add_argument("--start-date", dest="start", default=datetime.date.today().isoformat())
    ap.add_argument("--skip-weekends", action="store_true", dest="skip_weekends",
                    help="shift payment dates that land on Sat/Sun to the next Monday")
    ap.add_argument("--out", default="")
    ap.add_argument("--batch-name", dest="batch", default="")
    a = ap.parse_args()

    limit_c = cents(a.limit)
    inv = load(a.invoices)
    if not inv:
        sys.exit("no invoices found in " + a.invoices)
    for r in inv:
        r["amount_c"] = cents(r.get("amount"))
        r["gst_c"] = cents(r.get("gst")) if r.get("gst") else 0
    # oldest first; invoices with a missing/empty date sort LAST (flagged below)
    inv.sort(key=lambda r: (not (r.get("date") or "").strip(),
                            (r.get("date") or "").strip(),
                            str(r.get("invoice", ""))))

    days, cur, curtot = [], [], 0
    for r in inv:
        if cur and curtot + r["amount_c"] > limit_c:
            days.append(cur); cur, curtot = [], 0
        cur.append(r); curtot += r["amount_c"]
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
        grand += dtot; running += dtot
        over = "  (exceeds daily limit)" if dtot > limit_c else ""
        out.append(f"\n## Day {i} - {cd.isoformat()} - {sym}{money(dtot)}{over}\n")
        out.append("| Invoice | Date | Description | Amount |")
        out.append("|---|---|---|---:|")
        for r in grp:
            dstr = (r.get("date") or "").strip() or "no date — verify"
            out.append(f"| {r.get('invoice','')} | {dstr} | "
                       f"{r.get('description','')} | {sym}{money(r['amount_c'])} |")
        out.append(f"| | | **Day total** | **{sym}{money(dtot)}** |")
        out.append(f"| | | Running total | {sym}{money(running)} |")
        cd = next_pay_date(cd + datetime.timedelta(days=1))

    gst = sum(r["gst_c"] for r in inv)
    out.append(f"\n**Grand total: {sym}{money(grand)}**" + (f" (incl. tax {sym}{money(gst)})" if gst else ""))

    oversize = [r for r in inv if r["amount_c"] > limit_c]
    if oversize:
        out.append("")
        out.append(f"**{len(oversize)} invoice(s) exceed the {sym}{money(limit_c)} daily limit** — "
                   "each gets its own day and cannot be sent as a single transfer; "
                   "split across days or use another payment method:")
        for r in oversize:
            out.append(f"- {r.get('invoice','')} ({(r.get('date') or 'no date — verify')}): "
                       f"{sym}{money(r['amount_c'])}")
    nodate = [r for r in inv if not (r.get("date") or "").strip()]
    if nodate:
        out.append("")
        out.append(f"**{len(nodate)} invoice(s) have no date — verify** before paying "
                   "(scheduled last): " + ", ".join(str(r.get("invoice", "?")) for r in nodate))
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
    for r in nodate:
        print(f"WARNING: invoice {r.get('invoice','?')} has no date — verify (scheduled last)")


if __name__ == "__main__":
    main()
