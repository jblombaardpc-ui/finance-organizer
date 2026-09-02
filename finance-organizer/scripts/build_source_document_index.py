#!/usr/bin/env python3
"""Build a Source Document Index from `document:` metadata in a Beancount ledger.

Transactions in the ledger may carry metadata lines that point at the filed source
document, RELATIVE to the folder that holds the set's `main.beancount`:

    2026-03-04 * "Intact Insurance" "Annual premium"
      document: "../FY2026/Expenses/Insurance/2026-03-04 Intact Insurance 1234.56.pdf"
      document-2: "../FY2026/Expenses/Insurance/2026-03-04 Intact policy schedule.pdf"
      Expenses:Insurance   1234.56 CAD
      Assets:Bank:Chequing

This script writes a per-month index (Date | Entry | Amount | Source document) for one
set and period, as Markdown — or as PDF when `--pdf` is given and reportlab is installed.

Link integrity is checked across the WHOLE ledger, not just the period being indexed,
and the script EXITS 1 (listing each broken link) when any linked document is missing on
disk or lies outside the set's folder, so a renamed or moved file can never silently
detach from its entry. It also exits 1 if the ledger itself fails to load — an unloadable
ledger must not produce a clean-looking empty index. Run it after any ledger change and
as part of every month's close.

Usage:
  build_source_document_index.py --config .finance-organizer/config.yaml --set <set-id> \
      --period <YYYY | FYYYYY> [--out <file.md|file.pdf>] [--pdf]

--period FY2026 uses the set's fiscal_year_end from the config (same rule as reports.py).
Default --out: "<set folder>/Reports/<period> Source Document Index.md" (or .pdf), beside
the reports that reports.py writes. An explicit --out ending in .pdf implies --pdf.
"""
import argparse, os, re, sys, datetime, calendar
from xml.sax.saxutils import escape as xml_escape

META_RE = re.compile(r"^document(?:-\d+)?$")


def period_bounds(p, fye="12-31"):
    """Year-granularity subset of reports.period_bounds (FYYYYY or YYYY)."""
    p = p.strip().upper()
    if p.startswith("FY") and p[2:].isdigit() and len(p) == 6:
        y = int(p[2:])
        fm, fd = (int(x) for x in (fye or "12-31").split("-"))
        def fy_end(yy):
            return datetime.date(yy, fm, min(fd, calendar.monthrange(yy, fm)[1]))
        return fy_end(y - 1) + datetime.timedelta(days=1), fy_end(y)
    if len(p) == 4 and p.isdigit():
        y = int(p); return datetime.date(y, 1, 1), datetime.date(y, 12, 31)
    raise SystemExit(f"bad --period: {p} (use YYYY or FYYYYY)")


def scan(ledger_main, start, end, cur, set_root):
    """Return (rows, missing, no_amount).
    rows: (date, payee, narration, amount, [docs]) for linked entries INSIDE the period.
    missing: broken links anywhere in the ledger (any period) — a link is broken when the
    file does not exist or resolves outside set_root.
    no_amount: count of in-period linked entries with no posting in the operating currency."""
    try:
        from beancount import loader
        from beancount.core import data
    except ImportError:
        sys.exit("beancount required: pip install beancount --break-system-packages")
    entries, errors, _ = loader.load_file(ledger_main)
    if errors:
        print(f"LEDGER DOES NOT LOAD CLEANLY ({len(errors)} error(s)) — fix it before indexing:",
              file=sys.stderr)
        for err in errors[:10]:
            print(f"  {getattr(err, 'message', err)}", file=sys.stderr)
        sys.exit(1)
    base = os.path.dirname(os.path.abspath(ledger_main))
    root = os.path.abspath(set_root)
    rows, missing, no_amount = [], [], 0
    for e in entries:
        if not isinstance(e, data.Transaction):
            continue
        docs = [str(v) for k, v in sorted((e.meta or {}).items())
                if META_RE.match(k) and v not in (None, "")]
        # posting-level links count too
        for p in e.postings:
            docs += [str(v) for k, v in sorted((p.meta or {}).items())
                     if META_RE.match(k) and v not in (None, "")]
        if not docs:
            continue
        for d in docs:
            target = os.path.abspath(d if os.path.isabs(d) else os.path.join(base, d))
            if not os.path.exists(target):
                missing.append((e.date.isoformat(), e.payee or "", d, "file not found"))
            elif os.path.commonpath([root, target]) != root:
                missing.append((e.date.isoformat(), e.payee or "", d, "outside the set folder"))
        if not (start <= e.date <= end):
            continue
        amount = None
        for p in e.postings:
            if p.units is not None and p.units.currency == cur:
                amount = abs(float(p.units.number))
                break
        if amount is None:
            no_amount += 1
        rows.append((e.date, e.payee or "", e.narration or "", amount, docs))
    rows.sort(key=lambda r: r[0])
    return rows, missing, no_amount


def month_groups(rows, start, end):
    """Yield (label, rows) per calendar month in period order, skipping empty months."""
    d = datetime.date(start.year, start.month, 1)
    while d <= end:
        label = d.strftime("%B %Y")
        mrows = [r for r in rows if (r[0].year, r[0].month) == (d.year, d.month)]
        if mrows:
            yield label, mrows
        d = datetime.date(d.year + (d.month == 12), (d.month % 12) + 1, 1)


def caveat(no_amount, cur):
    return (f" {no_amount} linked entr{'y has' if no_amount == 1 else 'ies have'} no {cur} posting "
            f"and show a blank amount." if no_amount else "")


def to_markdown(label, period, rows, start, end, cur, no_amount=0):
    out = [f"# {label} — {period} Source Document Index", "",
           f"_Generated {datetime.date.today().isoformat()} from the ledger's `document:` "
           f"metadata ({len(rows)} linked entries, {start} to {end}). Paths are relative to the "
           "Beancount folder. Entries not listed are supported by the bank/card statements and "
           f"the filing convention.{caveat(no_amount, cur)}_", ""]
    for month, mrows in month_groups(rows, start, end):
        out += [f"## {month}", "", "| Date | Entry | Amount | Source document(s) |", "|---|---|---:|---|"]
        for date, payee, narr, amount, docs in mrows:
            entry = (payee + (" — " + narr if narr else "")).replace("|", "\\|")
            amt = f"{amount:,.2f} {cur}" if amount is not None else ""
            links = "<br>".join(d.replace("|", "\\|") for d in docs)
            out.append(f"| {date.isoformat()} | {entry} | {amt} | {links} |")
        out.append("")
    return "\n".join(out) + "\n"


def to_pdf(path, label, period, rows, start, end, cur, no_amount=0):
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle
    except ImportError:
        sys.exit("reportlab required for --pdf: pip install reportlab --break-system-packages "
                 "(or drop --pdf for Markdown)")
    st_h = ParagraphStyle("h", fontSize=14, fontName="Helvetica-Bold", spaceAfter=6)
    st_s = ParagraphStyle("s", fontSize=8.5, textColor=colors.grey, spaceAfter=10)
    st_m = ParagraphStyle("m", fontSize=11, fontName="Helvetica-Bold", spaceBefore=10, spaceAfter=4)
    st_c = ParagraphStyle("c", fontSize=7.5, leading=9)
    st_p = ParagraphStyle("p", fontSize=7.0, leading=8.5, textColor=colors.HexColor("#333366"))
    doc = SimpleDocTemplate(path, pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch,
                            leftMargin=0.55 * inch, rightMargin=0.55 * inch)
    # Every ledger string goes through reportlab's XML mini-parser: escape it, or an
    # "&" / "<" in a narration silently drops text (or crashes on an unbalanced tag).
    el = [Paragraph(xml_escape(f"{label} — {period} Source Document Index"), st_h),
          Paragraph(xml_escape(f"Generated {datetime.date.today().isoformat()} from the ledger's "
                    f"document links ({len(rows)} linked entries, {start} to {end}). Paths are "
                    "relative to the Beancount folder. Entries not listed are supported by the "
                    f"bank/card statements and the filing convention.{caveat(no_amount, cur)}"), st_s)]
    for month, mrows in month_groups(rows, start, end):
        el.append(Paragraph(xml_escape(month), st_m))
        data = [["Date", "Entry", "Amount", "Source document(s)"]]
        for date, payee, narr, amount, docs in mrows:
            entry = payee + (" — " + narr if narr else "")
            amt = f"{amount:,.2f}" if amount is not None else ""
            data.append([date.isoformat(), Paragraph(xml_escape(entry[:120]), st_c), amt,
                         Paragraph("<br/>".join(xml_escape(d.replace("../", "")) for d in docs), st_p)])
        t = Table(data, colWidths=[0.7 * inch, 2.5 * inch, 0.7 * inch, 3.4 * inch], repeatRows=1)
        t.setStyle(TableStyle([
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5),
            ("FONT", (0, 1), (0, -1), "Helvetica", 7), ("FONT", (2, 1), (2, -1), "Helvetica", 7),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ]))
        el.append(t)
    doc.build(el)


def main():
    try:
        import yaml
    except ImportError:
        sys.exit("pyyaml required: pip install pyyaml --break-system-packages")
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--set", required=True, dest="setid")
    ap.add_argument("--period", required=True, help="YYYY or FYYYYY")
    ap.add_argument("--out", default="")
    ap.add_argument("--pdf", action="store_true", help="write PDF (needs reportlab) instead of Markdown")
    a = ap.parse_args()

    with open(a.config) as f:
        cfg = yaml.safe_load(f)
    cur = (cfg.get("company", {}).get("locality", {}) or {}).get("currency", "USD")
    sets = {s["id"]: s for s in cfg.get("sets_of_books", [])}
    if a.setid not in sets:
        sys.exit(f"set '{a.setid}' not in config")
    s = sets[a.setid]
    if cfg.get("ledger", {}).get("backend", "beancount") != "beancount":
        sys.exit("the source document index needs the Beancount backend (document: metadata)")
    ledger_main = s.get("ledger_main")
    if not ledger_main:
        sys.exit(f"set '{a.setid}' has no ledger_main in config; add one under sets_of_books")
    base = os.path.dirname(os.path.dirname(os.path.abspath(a.config)))
    if not os.path.isabs(ledger_main):
        ledger_main = os.path.join(base, ledger_main)
    if not os.path.exists(ledger_main):
        sys.exit(f"ledger not found: {ledger_main}")

    period = a.period.strip().upper()
    start, end = period_bounds(period, s.get("fiscal_year_end") or "12-31")
    label = s.get("label", a.setid)
    folder = s.get("folder")
    if not folder:
        sys.exit(f"set '{a.setid}' has no folder in config; add one under sets_of_books")
    set_root = os.path.join(base, folder)
    if a.out and a.out.lower().endswith(".pdf"):
        a.pdf = True
    ext = ".pdf" if a.pdf else ".md"
    out = a.out or os.path.join(set_root, "Reports", f"{period} Source Document Index{ext}")

    rows, missing, no_amount = scan(ledger_main, start, end, cur, set_root)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    if a.pdf:
        to_pdf(out, label, period, rows, start, end, cur, no_amount)
    else:
        with open(out, "w") as f:
            f.write(to_markdown(label, period, rows, start, end, cur, no_amount))
    print(f"wrote {out}  ({len(rows)} linked entries)")
    if no_amount:
        print(f"note: {no_amount} linked entr{'y' if no_amount == 1 else 'ies'} with no {cur} posting (blank amount)")
    if missing:
        print(f"BROKEN DOCUMENT LINKS ({len(missing)}, whole ledger) — fix the link or the file, then re-run:")
        for date, payee, d, why in missing:
            print(f"  {date} {payee!r} -> {d}  [{why}]")
        sys.exit(1)


if __name__ == "__main__":
    main()
