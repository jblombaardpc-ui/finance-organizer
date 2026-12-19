#!/usr/bin/env python3
"""Build a self-contained HTML finance dashboard across the configured sets of books.

Usage:
  build_dashboard.py --config .finance-organizer/config.yaml \
      [--sets business,personal] [--out Dashboard.html]

Per set (Beancount backend): current-fiscal-year monthly income vs expenses,
income by stream, expenses by category, and asset/liability balances.
Simple backend: monthly in/out and category totals for the calendar year
(balances need Beancount). Adds a Payments Due section when the bill_reminders
module is on (parsed from the tracker) and a related-party section when the
related_party module is on. Output is one offline HTML file (Chart.js via CDN,
required only when the file is opened in a browser).

All amounts in the config's operating currency; other currencies are skipped.
"""
import argparse, csv, datetime, html, json, os, re, sys


def esc(s):
    return html.escape(str(s), quote=True)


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


def fy_window(fye, today):
    """(start_date, month_keys[]) for the fiscal year containing `today`.
    fye is 'MM-DD'; the FY starts the month after the FYE month."""
    m = int(fye.split("-")[0])
    if m == 12:
        start = datetime.date(today.year, 1, 1)
    else:
        start = datetime.date(today.year if today.month > m else today.year - 1, m + 1, 1)
    months, d = [], start
    while (d.year, d.month) <= (today.year, today.month):
        months.append(f"{d.year:04d}-{d.month:02d}")
        d = datetime.date(d.year + (d.month == 12), 1 if d.month == 12 else d.month + 1, 1)
    return start, months


def beancount_set(ledger_main, start, months, cur):
    from beancount import loader
    from beancount.core import data as bdata
    entries, errors, _ = loader.load_file(ledger_main)
    if errors:
        print(f"; note: {len(errors)} ledger error(s) ignored", file=sys.stderr)
    bal, mi, me, streams, cats, last = {}, {}, {}, {}, {}, None
    for e in entries:
        if not isinstance(e, bdata.Transaction):
            continue
        last = max(last or e.date, e.date)
        mk = f"{e.date.year:04d}-{e.date.month:02d}"
        for p in e.postings:
            if p.units is None or p.units.currency != cur:
                continue
            amt = float(p.units.number)
            root = p.account.split(":")[0]
            if root in ("Assets", "Liabilities"):
                bal[p.account] = bal.get(p.account, 0.0) + amt
            elif root == "Income" and e.date >= start and mk in months:
                mi[mk] = mi.get(mk, 0.0) - amt
                streams[p.account] = streams.get(p.account, 0.0) - amt
            elif root == "Expenses" and e.date >= start and mk in months:
                me[mk] = me.get(mk, 0.0) + amt
                c = ":".join(p.account.split(":")[:2])
                cats[c] = cats.get(c, 0.0) + amt
    bal = {a: round(v, 2) for a, v in bal.items() if abs(v) >= 0.005}
    return dict(balances=bal, monthly_income=mi, monthly_expense=me,
                streams=streams, cats=cats, last_date=str(last or ""))


def simple_set(csv_path, start, months, cur):
    mi, me, cats, last = {}, {}, {}, None
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            try:
                d = datetime.date.fromisoformat((r.get("date") or "").strip())
            except ValueError:
                continue
            last = max(last or d, d)
            mk = f"{d.year:04d}-{d.month:02d}"
            if d < start or mk not in months:
                continue
            try:
                inn, out = num(r.get("money_in")), num(r.get("money_out"))
            except ValueError as ex:
                print(f"warning: skipping row dated {d}: {ex}", file=sys.stderr)
                continue
            if inn:
                mi[mk] = mi.get(mk, 0.0) + inn
            if out:
                me[mk] = me.get(mk, 0.0) + out
                c = r.get("category") or "(uncategorized)"
                cats[c] = cats.get(c, 0.0) + out
    return dict(balances={}, monthly_income=mi, monthly_expense=me,
                streams={}, cats=cats, last_date=str(last or ""),
                note="simple ledger: cash in/out only; balances need the Beancount backend")


def md_tables(path):
    """Extract pipe tables from a Markdown file -> [(header_cells, rows)]."""
    tables, cur_t = [], None
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c):
                continue
            if cur_t is None:
                cur_t = [cells, []]
            else:
                cur_t[1].append(cells)
        else:
            if cur_t and cur_t[1]:
                tables.append(cur_t)
            cur_t = None
    if cur_t and cur_t[1]:
        tables.append(cur_t)
    return tables


def related_rows(setdata, overlap):
    pats = [p for p in (overlap.get("shareholder_loan_account"),
                        overlap.get("due_from_business_account")) if p]
    pats += ["DueFromRelatedParties", "DueToRelatedParties", "DueFromBusiness", "DueToShareholder"]
    rows = []
    for a, v in sorted(setdata.get("balances", {}).items()):
        if any(p in a for p in pats):
            rows.append([a, v])
    return rows


def payment_alert(row):
    """True when a Payments Due row records a missed or short payment (bill-reminders step 2b)."""
    return any(re.search(r"\b(MISSED|UNDERPAID)\b", str(c)) for c in row)


HTML_HEAD = """<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.5.1/dist/chart.umd.js" integrity="sha384-hfkuqrKeWFmnTMWN31VWyoe8xgdTADD11kgxmdpx2uyE6j5Az5uZq6u6AKYYmAOw" crossorigin="anonymous"></script>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--hdr:#16233a;--txt:#1f2430;--mut:#6c757d;--neg:#c0392b;--radius:10px;--gap:16px}}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:var(--bg);color:var(--txt);line-height:1.5}}
.wrap{{max-width:1380px;margin:0 auto;padding:var(--gap)}}
header{{background:var(--hdr);color:#fff;padding:20px 24px;border-radius:var(--radius);margin-bottom:var(--gap)}}
header h1{{font-size:20px;font-weight:600}} header .sub{{font-size:12.5px;color:rgba(255,255,255,.75)}}
h2{{font-size:15px;font-weight:600;margin:22px 4px 10px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:var(--gap);margin-bottom:var(--gap)}}
.kpi{{background:var(--card);border-radius:var(--radius);padding:14px 18px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.kpi .l{{font-size:11.5px;color:var(--mut);text-transform:uppercase;letter-spacing:.5px}}
.kpi .v{{font-size:22px;font-weight:700}} .kpi .v.neg{{color:var(--neg)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(400px,1fr));gap:var(--gap)}}
.card{{background:var(--card);border-radius:var(--radius);padding:18px 22px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
tr.alert td{{color:var(--neg);font-weight:700}}
.card.wide{{grid-column:1/-1}} .card h3{{font-size:13.5px;font-weight:600;margin-bottom:12px}}
.card canvas{{max-height:290px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th{{text-align:left;padding:7px 10px;border-bottom:2px solid #dee2e6;color:var(--mut);font-size:11.5px;text-transform:uppercase;letter-spacing:.5px}}
td{{padding:7px 10px;border-bottom:1px solid #f0f0f0}} tr:last-child td{{border-bottom:none}}
td.num,th.num{{text-align:right;font-variant-numeric:tabular-nums}} .neg{{color:var(--neg)}}
.muted{{color:var(--mut);font-size:12px}} footer{{margin:24px 4px;font-size:12px;color:var(--mut)}}
@media print{{body{{background:#fff}}.card{{break-inside:avoid;box-shadow:none;border:1px solid #dee2e6}}}}
</style></head><body><div class="wrap">
<header><h1>{title}</h1><div class="sub">{sub}</div></header>
"""

JS_LIB = """<script>
const fmt=v=>(v<0?'-':'')+'__SYM__'+Math.abs(v).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
const fmtK=v=>'__SYM__'+(Math.abs(v)>=1000?(v/1000).toFixed(0)+'k':v.toFixed(0));
const C=['#4C72B0','#DD8452','#55A868','#C44E52','#8172B3','#937860','#5f9ea0','#b56576','#6b8e23','#708090','#cd853f','#2f4f4f','#9370db'];
Chart.defaults.font.size=12;
function monthly(id,labels,inc,exp){new Chart(document.getElementById(id),{type:'bar',data:{labels,datasets:[
 {label:'Income',data:inc,backgroundColor:'#4C72B0CC',borderRadius:4},
 {label:'Expenses',data:exp,backgroundColor:'#C44E52CC',borderRadius:4},
 {label:'Net',type:'line',data:inc.map((v,i)=>v-exp[i]),borderColor:'#55A868',backgroundColor:'#55A868',borderWidth:2,tension:.3,pointRadius:3}]},
 options:{responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
 plugins:{legend:{position:'top',labels:{usePointStyle:true}},tooltip:{callbacks:{label:c=>`${c.dataset.label}: ${fmt(c.parsed.y)}`}}},
 scales:{x:{grid:{display:false}},y:{ticks:{callback:v=>fmtK(v)}}}}});}
function donut(id,labels,data){new Chart(document.getElementById(id),{type:'doughnut',
 data:{labels,datasets:[{data,backgroundColor:C.map(c=>c+'CC'),borderColor:'#fff',borderWidth:2}]},
 options:{responsive:true,maintainAspectRatio:false,cutout:'58%',plugins:{legend:{position:'right',labels:{usePointStyle:true,padding:12}},
 tooltip:{callbacks:{label:c=>{const t=c.dataset.data.reduce((a,b)=>a+b,0);return `${c.label}: ${fmt(c.parsed)} (${(c.parsed/t*100).toFixed(1)}%)`;}}}}}});}
function hbar(id,labels,data){new Chart(document.getElementById(id),{type:'bar',
 data:{labels,datasets:[{data,backgroundColor:C.map(c=>c+'CC'),borderRadius:4}]},
 options:{indexAxis:'y',responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false},
 tooltip:{callbacks:{label:c=>fmt(c.parsed.x)}},},scales:{x:{ticks:{callback:v=>fmtK(v)}},y:{grid:{display:false}}}}});}
</script>"""


def bal_table(bal):
    rows = sorted(bal.items(), key=lambda kv: (not kv[0].startswith("Assets"), -abs(kv[1])))
    tr = "".join(f'<tr><td>{esc(a)}</td><td class="num{" neg" if v<0 else ""}">'
                 f'{v:,.2f}</td></tr>' for a, v in rows)
    return f'<table><thead><tr><th>Account</th><th class="num">Balance</th></tr></thead><tbody>{tr}</tbody></table>'


def render_set(i, s, d, cur):
    sid, label = s["id"], s.get("label", s["id"])
    months = d["_months"]
    inc = [round(d["monthly_income"].get(m, 0.0), 2) for m in months]
    exp = [round(d["monthly_expense"].get(m, 0.0), 2) for m in months]
    labels = list(months[:-1]) + [months[-1] + "*"] if months else []
    ti, te = sum(inc), sum(exp)
    assets = sum(v for a, v in d["balances"].items() if a.startswith("Assets"))
    liabs = sum(v for a, v in d["balances"].items() if a.startswith("Liabilities"))
    out = [f'<h2>{esc(label)} <span class="muted">(FYE {esc(s.get("fiscal_year_end","12-31"))}'
           f'{"; ledger to " + esc(d["last_date"]) if d["last_date"] else ""})</span></h2>']
    out.append('<div class="kpis">'
               f'<div class="kpi"><div class="l">Income FYTD</div><div class="v">{ti:,.0f} {cur}</div></div>'
               f'<div class="kpi"><div class="l">Expenses FYTD</div><div class="v">{te:,.0f} {cur}</div></div>'
               f'<div class="kpi"><div class="l">Net FYTD</div><div class="v{" neg" if ti-te<0 else ""}">{ti-te:,.0f} {cur}</div></div>'
               + (f'<div class="kpi"><div class="l">Assets</div><div class="v">{assets:,.0f} {cur}</div></div>'
                  f'<div class="kpi"><div class="l">Liabilities</div><div class="v neg">{liabs:,.0f} {cur}</div></div>'
                  if d["balances"] else "") + '</div>')
    out.append('<div class="grid">')
    out.append(f'<div class="card wide"><h3>Monthly income vs expenses (* = partial month)</h3>'
               f'<canvas id="m{i}" height="110"></canvas></div>')
    js = [f'monthly("m{i}",{json.dumps(labels)},{json.dumps(inc)},{json.dumps(exp)});']
    if d["streams"]:
        st = sorted(d["streams"].items(), key=lambda kv: -kv[1])
        out.append(f'<div class="card"><h3>Income by stream — FYTD</h3><canvas id="s{i}"></canvas></div>')
        js.append(f'donut("s{i}",{json.dumps([a for a,_ in st])},{json.dumps([round(v,2) for _,v in st])});')
    if d["cats"]:
        ct = sorted(d["cats"].items(), key=lambda kv: -kv[1])
        out.append(f'<div class="card"><h3>Expenses by category — FYTD</h3><canvas id="e{i}"></canvas></div>')
        js.append(f'hbar("e{i}",{json.dumps([a for a,_ in ct])},{json.dumps([round(v,2) for _,v in ct])});')
    if d["balances"]:
        out.append(f'<div class="card"><h3>Balances</h3>{bal_table(d["balances"])}</div>')
    if d.get("note"):
        out.append(f'<div class="card"><p class="muted">{esc(d["note"])}</p></div>')
    out.append('</div>')
    return "\n".join(out), "\n".join(js)


def main():
    try:
        import yaml
    except ImportError:
        sys.exit("pyyaml required: pip install pyyaml --break-system-packages")
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--sets", default="", help="comma-separated set ids (default: all with a ledger)")
    ap.add_argument("--out", default="Dashboard.html")
    a = ap.parse_args()
    with open(a.config) as f:
        cfg = yaml.safe_load(f)
    cur = (cfg.get("company", {}).get("locality", {}) or {}).get("currency", "USD")
    sym = {"CAD": "$", "USD": "$", "EUR": "€", "GBP": "£", "AUD": "$", "NZD": "$"}.get(cur, "")
    backend = cfg.get("ledger", {}).get("backend", "beancount")
    today = datetime.date.today()
    base = os.path.dirname(os.path.abspath(a.config))
    root = os.path.dirname(base) if os.path.basename(base) == ".finance-organizer" else base

    want = [s.strip() for s in a.sets.split(",") if s.strip()]
    sets = [s for s in cfg.get("sets_of_books", []) if not want or s["id"] in want]
    if not sets:
        sys.exit("no matching sets_of_books in config")

    sections, scripts, skipped, loaded = [], [], [], []
    for i, s in enumerate(sets):
        lm = s.get("ledger_main")
        if not lm:
            skipped.append(s["id"])
            continue
        path = lm if os.path.isabs(lm) else os.path.join(root, lm)
        if not os.path.exists(path):
            skipped.append(f'{s["id"]} (missing {lm})')
            continue
        start, months = fy_window(s.get("fiscal_year_end", "12-31"), today)
        d = (beancount_set if backend == "beancount" else simple_set)(path, start, months, cur)
        d["_months"] = months
        d["_set"] = s
        sec, js = render_set(i, s, d, cur)
        sections.append(sec)
        scripts.append(js)
        loaded.append(d)

    br = cfg.get("bill_reminders") or {}
    if (cfg.get("modules", {}) or {}).get("bill_reminders") and br.get("tracker_path"):
        tp = os.path.join(root, br["tracker_path"])
        if os.path.exists(tp):
            parts = ['<h2>Payments due</h2><div class="card">']
            for hdr, rows in md_tables(tp):
                parts.append('<table><thead><tr>' + "".join(f'<th>{esc(h)}</th>' for h in hdr)
                             + '</tr></thead><tbody>'
                             + "".join(('<tr class="alert">' if payment_alert(r) else '<tr>')
                                       + "".join(f'<td>{esc(c)}</td>' for c in r) + '</tr>' for r in rows)
                             + '</tbody></table><br>')
            parts.append(f'<p class="muted">From {esc(br["tracker_path"])} — refresh via the bill-reminders skill.</p></div>')
            sections.append("\n".join(parts))

    if (cfg.get("modules", {}) or {}).get("related_party"):
        overlap = cfg.get("overlap", {}) or {}
        rows = []
        for d in loaded:
            for acct, v in related_rows(d, overlap):
                rows.append((d["_set"].get("label", d["_set"]["id"]), acct, v))
        if rows:
            tr = "".join(f'<tr><td>{esc(lbl)}</td><td>{esc(acct)}</td>'
                         f'<td class="num{" neg" if v<0 else ""}">{v:,.2f}</td></tr>'
                         for lbl, acct, v in rows)
            sections.append('<h2>Related-party &amp; shareholder positions</h2><div class="card">'
                            '<table><thead><tr><th>Set</th><th>Account</th><th class="num">Balance</th></tr></thead>'
                            f'<tbody>{tr}</tbody></table>'
                            '<p class="muted">Positive = owed to this set; negative = this set owes. '
                            'Details live in the related-party flag docs.</p></div>')

    title = f'{cfg.get("company", {}).get("name", "Finance")} — Dashboard'
    sub = f'Generated {today.isoformat()} · currency {cur}' + (f' · skipped: {", ".join(skipped)}' if skipped else "")
    doc = [HTML_HEAD.format(title=esc(title), sub=esc(sub))]
    doc += sections
    doc.append(f'<footer>Built by finance-organizer build_dashboard.py from the configured ledgers. '
               f'Read-only — nothing here writes to the books.</footer></div>')
    doc.append(JS_LIB.replace("__SYM__", sym))
    doc.append("<script>" + "\n".join(scripts) + "</script></body></html>")

    outp = a.out if os.path.isabs(a.out) else os.path.join(root, a.out)
    with open(outp, "w", encoding="utf-8") as f:
        f.write("\n".join(doc))
    print(f"wrote {outp} ({len(sections)} section(s))" + (f"; skipped {skipped}" if skipped else ""))


if __name__ == "__main__":
    main()
