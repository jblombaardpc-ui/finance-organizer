#!/usr/bin/env python3
"""Generate basic financial statements from the configured ledger.

Usage:
  reports.py --config .finance-organizer/config.yaml --set <set-id> \
      --period <YYYY | YYYY-MM | YYYY-Qn | FYYYYY> [--out report.md] [--csv <ledger.csv>]

--period FY2026 uses the set's fiscal_year_end from the config (e.g. FYE 08-31 ->
2025-09-01..2026-08-31; FYE 12-31 is the same as --period 2026).

Beancount backend: reads the set's ledger via the loader -> income statement (period
flows) + balance sheet (as of period end, with earnings-to-date folded into equity so
it balances). Simple backend: aggregates the set's CSV ledger by category for the
period (income/cash summary; a full balance sheet needs the Beancount backend).
Rows whose date or amount can't be parsed are skipped AND counted — the report says
so. Amount parsing tolerates $/€/£, thousands separators, decimal commas
("1.234,56"), and accounting negatives ("(45.00)").
Operating currency comes from the config. Writes/prints Markdown.

The period must end on or before the last COMPLETE calendar month. A period that
runs into the current or a future month is refused unless --allow-partial is given,
in which case the report is stamped PARTIAL — a half-booked month with spread
accruals and no matching income otherwise reads as a genuine loss.
"""
import argparse, csv, os, re, sys, datetime, calendar


def period_bounds(p, fye="12-31"):
    p = p.strip().upper()
    if p.startswith("FY") and p[2:].isdigit() and len(p) == 6:
        y = int(p[2:])
        fm, fd = (int(x) for x in (fye or "12-31").split("-"))
        def fy_end(yy):  # exact FYE day, clamped DOWN when the month is shorter
            # (write 02-29 for a last-day-of-February FYE; non-leap years use 02-28)
            return datetime.date(yy, fm, min(fd, calendar.monthrange(yy, fm)[1]))
        end = fy_end(y)
        start = fy_end(y - 1) + datetime.timedelta(days=1)
        return start, end
    if len(p) == 4 and p.isdigit():
        y = int(p); return datetime.date(y, 1, 1), datetime.date(y, 12, 31)
    if "-Q" in p:
        ys, qs = p.split("-Q"); y = int(ys); q = int(qs)
        if not 1 <= q <= 4:
            raise SystemExit(f"bad --period: {p} (quarter must be 1-4)")
        m0 = (q - 1) * 3 + 1; m1 = m0 + 2
        return datetime.date(y, m0, 1), datetime.date(y, m1, calendar.monthrange(y, m1)[1])
    if len(p) == 7 and p[4] == "-":
        y = int(p[:4]); m = int(p[5:7])
        if not 1 <= m <= 12:
            raise SystemExit(f"bad --period: {p} (month must be 01-12)")
        return datetime.date(y, m, 1), datetime.date(y, m, calendar.monthrange(y, m)[1])
    raise SystemExit(f"bad --period: {p} (use YYYY, YYYY-MM, YYYY-Qn, or FYYYYY)")


def last_complete_month_end(today=None):
    """The last day of the most recent COMPLETE calendar month."""
    today = today or datetime.date.today()
    return datetime.date(today.year, today.month, 1) - datetime.timedelta(days=1)


def partial_period_check(start, end, allow_partial, today=None):
    """Refuse (or, with allow_partial, annotate) a period that runs past the last
    complete month. A statement that quietly includes a half-booked or future month
    reads as a real result — annual/spread accruals with no matching income look like
    a loss, and the caller has no way to tell. Returns a note string or ''."""
    cutoff = last_complete_month_end(today)
    if end <= cutoff:
        return ""
    if not allow_partial:
        raise SystemExit(
            f"period ends {end}, after the last complete month ({cutoff}). "
            f"Report a completed period, or pass --allow-partial to include the "
            f"partial/future month(s) explicitly (the report will say so).")
    return (f"⚠ PARTIAL PERIOD: runs to {end}, past the last complete month ({cutoff}); "
            f"figures after {cutoff} are incomplete — nothing has been projected.")


def money(x):
    return f"{float(x):,.2f}"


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


def num(x):
    """Money → float via clean_money; raises ValueError on garbage (caller skips+warns)."""
    return float(clean_money(x) or 0)


def beancount_report(ledger_main, start, end, cur):
    from beancount import loader
    from beancount.core import data
    entries, errors, _ = loader.load_file(ledger_main)
    if errors:
        print(f"; note: {len(errors)} ledger error(s) ignored for reporting", file=sys.stderr)
    is_acc, bs_acc, earn = {}, {}, 0.0
    for e in entries:
        if not isinstance(e, data.Transaction):
            continue
        for p in e.postings:
            if p.units is None or p.units.currency != cur:
                continue
            amt = float(p.units.number)
            root = p.account.split(":")[0]
            if root in ("Income", "Expenses"):
                if start <= e.date <= end:
                    is_acc[p.account] = is_acc.get(p.account, 0.0) + amt
                if e.date <= end:
                    earn += amt
            elif root in ("Assets", "Liabilities", "Equity") and e.date <= end:
                bs_acc[p.account] = bs_acc.get(p.account, 0.0) + amt
    return is_acc, bs_acc, -earn  # earnings-to-date positive = -(income+expense postings)


def fmt_is(is_acc, cur):
    rev = {a: -v for a, v in is_acc.items() if a.startswith("Income")}
    exp = {a: v for a, v in is_acc.items() if a.startswith("Expenses")}
    tr, te = sum(rev.values()), sum(exp.values())
    out = ["## Income statement", "", "**Revenue**"]
    out += [f"- {a}: {money(v)} {cur}" for a, v in sorted(rev.items())] or ["- (none)"]
    out += [f"- **Total revenue: {money(tr)} {cur}**", "", "**Expenses**"]
    out += [f"- {a}: {money(v)} {cur}" for a, v in sorted(exp.items())] or ["- (none)"]
    out += [f"- **Total expenses: {money(te)} {cur}**", "", f"**Net income: {money(tr - te)} {cur}**"]
    return "\n".join(out)


def fmt_bs(bs_acc, earn, cur):
    assets = {a: v for a, v in bs_acc.items() if a.startswith("Assets")}
    liab = {a: -v for a, v in bs_acc.items() if a.startswith("Liabilities")}
    eq = {a: -v for a, v in bs_acc.items() if a.startswith("Equity")}
    ta, tl, teq = sum(assets.values()), sum(liab.values()), sum(eq.values()) + earn
    out = ["## Balance sheet (as of period end)", "", "**Assets**"]
    out += [f"- {a}: {money(v)} {cur}" for a, v in sorted(assets.items())] or ["- (none)"]
    out += [f"- **Total assets: {money(ta)} {cur}**", "", "**Liabilities**"]
    out += [f"- {a}: {money(v)} {cur}" for a, v in sorted(liab.items())] or ["- (none)"]
    out += [f"- **Total liabilities: {money(tl)} {cur}**", "", "**Equity**"]
    out += [f"- {a}: {money(v)} {cur}" for a, v in sorted(eq.items())]
    out += [f"- Earnings to date (not yet closed): {money(earn)} {cur}",
            f"- **Total equity: {money(teq)} {cur}**", ""]
    bal = "balances" if abs(ta - (tl + teq)) < 0.01 else "DOES NOT BALANCE"
    out += [f"_Check: assets {money(ta)} vs liabilities + equity {money(tl + teq)} -> {bal}_"]
    return "\n".join(out)


def simple_report(csv_path, start, end, cur):
    cats, accts, skipped = {}, {}, []
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for lineno, r in enumerate(csv.DictReader(f), start=2):
            if None in r:
                skipped.append((lineno, "extra columns — unquoted decimal-comma amount? quote it"))
                continue
            try:
                dd = datetime.date.fromisoformat((r.get("date") or "").strip())
            except ValueError:
                skipped.append((lineno, f"unparseable date {r.get('date')!r}"))
                continue
            if not (start <= dd <= end):
                continue
            try:
                net = num(r.get("money_in")) - num(r.get("money_out"))
            except ValueError:
                skipped.append((lineno, f"unparseable amount in={r.get('money_in')!r} out={r.get('money_out')!r}"))
                continue
            cats[r.get("category") or "(uncategorized)"] = cats.get(r.get("category") or "(uncategorized)", 0.0) + net
            accts[r.get("account") or "(unknown)"] = accts.get(r.get("account") or "(unknown)", 0.0) + net
    inflow = sum(v for v in cats.values() if v > 0)
    outflow = sum(-v for v in cats.values() if v < 0)
    out = ["## Income / cash summary (simple ledger)", "", "**By category (net in - out)**"]
    if skipped:
        for lineno, why in skipped:
            print(f"WARNING: skipped ledger line {lineno}: {why}", file=sys.stderr)
    out += [f"- {c}: {money(v)} {cur}" for c, v in sorted(cats.items(), key=lambda kv: -kv[1])]
    out += [f"- **Net: {money(inflow - outflow)} {cur}**  (in {money(inflow)} / out {money(outflow)})",
            "", "**By account (net movement in period)**"]
    out += [f"- {a}: {money(v)} {cur}" for a, v in sorted(accts.items())]
    if skipped:
        out += ["", f"**⚠ {len(skipped)} row(s) skipped (unparseable date/amount — totals exclude them):**"]
        out += [f"- line {lineno}: {why}" for lineno, why in skipped[:10]]
        if len(skipped) > 10:
            out += [f"- … and {len(skipped) - 10} more (see stderr)"]
    out += ["", "_A full balance sheet needs opening balances — use the Beancount backend for that._"]
    return "\n".join(out)


def main():
    try:
        import yaml
    except ImportError:
        sys.exit("pyyaml required: pip install pyyaml --break-system-packages")
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--set", required=True, dest="setid")
    ap.add_argument("--period", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--csv", default="")
    ap.add_argument("--allow-partial", action="store_true",
                    help="permit a period that extends past the last complete month "
                         "(the report is stamped as partial)")
    a = ap.parse_args()

    with open(a.config) as f:
        cfg = yaml.safe_load(f)
    cur = (cfg.get("company", {}).get("locality", {}) or {}).get("currency", "USD")
    sets = {s["id"]: s for s in cfg.get("sets_of_books", [])}
    if a.setid not in sets:
        sys.exit(f"set '{a.setid}' not in config")
    s = sets[a.setid]
    start, end = period_bounds(a.period, s.get("fiscal_year_end") or "12-31")
    partial_note = partial_period_check(start, end, a.allow_partial)
    backend = cfg.get("ledger", {}).get("backend", "beancount")
    base = os.path.dirname(os.path.dirname(os.path.abspath(a.config)))  # working folder (config is in .finance-organizer/)

    head = [f"# Financial report - {s.get('label', a.setid)}",
            f"_Period: {a.period} ({start} to {end}) · {cur} · {backend} ledger_", ""]
    if partial_note:
        head += [f"**{partial_note}**", ""]
        print(partial_note, file=sys.stderr)
    body = []
    if backend == "beancount":
        main_path = s.get("ledger_main")
        if not main_path:
            sys.exit(f"set '{a.setid}' has no ledger_main in config; add one under sets_of_books")
        if not os.path.isabs(main_path):
            main_path = os.path.join(base, main_path)
        is_acc, bs_acc, earn = beancount_report(main_path, start, end, cur)
        body += [fmt_is(is_acc, cur), "", fmt_bs(bs_acc, earn, cur)]
    else:
        csv_path = a.csv or os.path.join(base, s.get("folder", ""), "Ledger", f"{a.setid}-ledger.csv")
        if not os.path.exists(csv_path):
            sys.exit(f"simple ledger not found: {csv_path}")
        body.append(simple_report(csv_path, start, end, cur))

    text = "\n".join(head + body) + "\n"
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        with open(a.out, "w") as f:
            f.write(text)
        print("wrote", a.out)
    else:
        print(text)


if __name__ == "__main__":
    main()
