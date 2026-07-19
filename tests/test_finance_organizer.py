#!/usr/bin/env python3
"""Regression tests for the finance-organizer marketplace scripts.

Run via tests/run_tests.sh (or `python3 tests/test_finance_organizer.py`).
Plain asserts, no framework. Needs: pyyaml, openpyxl, beancount, pypdf
(pip install <pkg> --break-system-packages). Offline; writes only to a temp dir.

These encode every defect found by the 2026-07 audits so none can regress
silently. Add a test with every future fix.
"""
import csv, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "finance-organizer", "scripts")
B = os.path.join(ROOT, "finance-organizer-brock", "scripts")
sys.path.insert(0, S)

PASS = 0


def ok(name):
    global PASS
    PASS += 1
    print(f"  ok  {name}")


def run(script, *args, cwd=None):
    return subprocess.run([sys.executable, script, *args],
                          capture_output=True, text=True, cwd=cwd)


def test_clean_money_copies_identical():
    bodies = []
    for f in [os.path.join(S, "build_payment_plan.py"), os.path.join(S, "reports.py"),
              os.path.join(S, "claims_tracker.py"), os.path.join(S, "build_dashboard.py"),
              os.path.join(B, "fill_brock_claim.py")]:
        t = open(f).read()
        i = t.index("def clean_money(x):")
        bodies.append(t[i:t.index("\n\n\ndef ", i)])
    assert all(b == bodies[0] for b in bodies), "clean_money copies have drifted"
    ok("clean_money byte-identical in all five scripts")


def test_money_parsing():
    from claims_tracker import parse_amount
    good = {"40,55": 40.55, "1.234,56": 1234.56, "$1,234.56": 1234.56, "(45.00)": -45.0,
            "(-45.00)": -45.0, "€2.500,00": 2500.0, "1 234,56": 1234.56,
            "1,234": 1234.0, "12,34": 12.34, "890,00": 890.0, "+1,234.56": 1234.56,
            "+45": 45.0, "0,5": 0.5, "-1.234,56": -1234.56, "12.345.678,90": 12345678.90}
    for t, want in good.items():
        got = parse_amount(t)
        assert got == want, (t, got, want)
    for bad in ["4.500", "1.234", "1,2345", "12.34,56", "1.23,45", "1.2.3,4",
                "1..234,56", "123.4,5", "garbage", ""]:
        try:
            parse_amount(bad)
            raise AssertionError(f"no error for {bad!r}")
        except ValueError:
            pass
    ok("money parsing: locales correct, ambiguous formats abort")


def test_fee_rounding_half_up():
    r = run(os.path.join(S, "claims_tracker.py"), "--tracker", os.path.join(TMP, "fee.csv"),
            "--item", "P|2026-01-01|a|2.30", "--admin-fee-pct", "0.05", "--tax-on-fee-pct", "0.05")
    assert "Admin fee: 0.12" in r.stdout, r.stdout  # Excel ROUND(0.115)=0.12, not banker's 0.11
    ok("fee rounding matches Excel ROUND (half-up on exact half-cents)")


def test_claims_dup_guard_and_eligibility():
    tr = os.path.join(TMP, "dup.csv")
    run(os.path.join(S, "claims_tracker.py"), "--tracker", tr, "--item", "Jane|2026-05-01|Rx|$40.55|Y")
    r = run(os.path.join(S, "claims_tracker.py"), "--tracker", tr, "--item", "Jane|2026-5-1|Rx|40,55|Y")
    assert "SKIP duplicate" in r.stdout, r.stdout  # date + format normalized
    r = run(os.path.join(S, "claims_tracker.py"), "--tracker", tr, "--item", "Bob|2026-05-03|Dental|100.00|")
    assert "Total Claim (eligible): 140.55" in r.stdout, r.stdout  # trailing pipe defaults to Y
    r = run(os.path.join(S, "claims_tracker.py"), "--tracker", os.path.join(TMP, "x.xlsx"),
            "--item", "A|2026-01-01|b|1")
    assert r.returncode != 0 and "CSV" in (r.stdout + r.stderr)  # refuses .xlsx
    ok("claims tracker: normalized dup guard, eligible default, xlsx refusal")


def test_no_trailing_newline_append():
    tr = os.path.join(TMP, "nn.csv")
    with open(tr, "w") as f:
        f.write("date,patient,description,amount,eligible,notes\n2026-05-01,Pat,Rx,40.55,Y,")
    r = run(os.path.join(S, "claims_tracker.py"), "--tracker", tr, "--item", "Pat|2026-06-01|Dental|100.00")
    assert "Total Claim (eligible): 140.55" in r.stdout, r.stdout
    assert len(open(tr).read().strip().splitlines()) == 3
    ok("append onto newline-less CSV does not merge rows")


def test_bom_csv():
    led = os.path.join(TMP, "bom.csv")
    with open(led, "wb") as f:
        f.write("﻿date,description,account,category,money_in,money_out,set,notes\n"
                "2026-05-01,Pay,Chq,Salary,5000.00,,pers,\n".encode("utf-8"))
    cfg = os.path.join(TMP, ".finance-organizer", "config.yaml")
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    with open(cfg, "w") as f:
        f.write("version: 1\ncompany: {name: T, locality: {currency: USD}}\n"
                "ledger: {backend: simple}\nsets_of_books:\n"
                "  - {id: pers, label: P, type: personal, fiscal_year_end: '12-31', folder: P}\n")
    r = run(os.path.join(S, "reports.py"), "--config", cfg, "--set", "pers",
            "--period", "2026-05", "--csv", led)
    assert "5,000.00" in r.stdout, r.stdout  # BOM must not zero the report
    ok("BOM'd (Excel CSV UTF-8) ledger reports correctly")


def test_reports_skips_and_periods():
    led = os.path.join(TMP, "sk.csv")
    with open(led, "w") as f:
        f.write("date,description,account,category,money_in,money_out,set,notes\n"
                "2026-05-01,Good,Chq,Food,,100.00,pers,\n"
                "05/02/2026,Rent,Chq,Housing,,1800.00,pers,\n")
    cfg = os.path.join(TMP, ".finance-organizer", "config.yaml")
    r = run(os.path.join(S, "reports.py"), "--config", cfg, "--set", "pers",
            "--period", "2026-05", "--csv", led)
    assert "skipped" in r.stdout and "skipped" in r.stderr, (r.stdout, r.stderr)
    r = run(os.path.join(S, "reports.py"), "--config", cfg, "--set", "pers",
            "--period", "2026-13", "--csv", led)
    assert r.returncode != 0 and "bad --period" in (r.stdout + r.stderr)
    import datetime
    from reports import period_bounds
    assert period_bounds("FY2026", "08-31") == (datetime.date(2025, 9, 1), datetime.date(2026, 8, 31))
    assert period_bounds("FY2026", "04-28") == (datetime.date(2025, 4, 29), datetime.date(2026, 4, 28))
    assert period_bounds("FY2028", "02-29")[1] == datetime.date(2028, 2, 29)
    assert period_bounds("FY2027", "02-29")[1] == datetime.date(2027, 2, 28)
    ok("reports: skipped-row reporting, clean period errors, exact FY bounds")


def test_payment_plan():
    inv = os.path.join(TMP, "inv.csv")
    with open(inv, "w") as f:
        f.write("invoice,date,description,amount\n"
                "C1,2026-05-01,Credit,-500.00\nI2,2026-05-02,A,3000.00\n"
                "I3,2026-5-3,B,3200.00\nI4,,NoDate,100.00\nI5,05/06/2026,BadDate,50.00\n")
    out = os.path.join(TMP, "plan.md")
    r = run(os.path.join(S, "build_payment_plan.py"), "--invoices", inv, "--limit", "6000",
            "--start-date", "2026-07-13", "--out", out)
    assert r.returncode == 0, r.stderr
    plan = open(out).read()
    assert plan.count("## Day") == 2, plan            # positive-sum packing splits 3000+3200
    assert "credit — confirm netting" in plan
    assert "no date — verify" in plan
    assert "unrecognized date format" in plan          # bad-format dates flagged + last
    assert plan.index("| I2 ") < plan.index("| I3 ")   # ISO-normalized ordering
    assert plan.index("| I3 ") < plan.index("| I5 ")   # bad date sorts last
    r = run(os.path.join(S, "build_payment_plan.py"), "--invoices", inv)
    assert r.returncode != 0                           # --limit required
    unq = os.path.join(TMP, "unq.csv")
    with open(unq, "w") as f:
        f.write("invoice,date,description,amount\nI1,2026-05-01,x,4.500,00\n")
    r = run(os.path.join(S, "build_payment_plan.py"), "--invoices", unq, "--limit", "5000")
    assert r.returncode != 0 and "UNQUOTED" in (r.stdout + r.stderr)
    ok("payment plan: packing, credit/no-date/bad-date flags, unquoted-comma abort")


def test_rename_ledger_and_dedup():
    led = os.path.join(TMP, "led.csv")
    doc = os.path.join(TMP, "doc.txt")
    open(doc, "w").write("content")
    open(led, "w").close()  # 0-byte pre-existing ledger
    run(os.path.join(S, "append_rename_ledger.py"), "--ledger", led, "--new", doc)
    r = run(os.path.join(S, "dedup_check.py"), "--file", doc, "--ledger", led)
    assert "DUPLICATE_MD5" in r.stdout, r.stdout       # header written despite 0-byte file
    with open(led, "a") as f:
        f.write("2026-07-12,stray\n")                  # short row
    r = run(os.path.join(S, "dedup_check.py"), "--file", doc, "--ledger", led)
    assert "DUPLICATE_MD5" in r.stdout and "Traceback" not in r.stderr
    ok("rename ledger: 0-byte header, short-row tolerance, dedup round-trip")


def test_init_beancount():
    cfg = os.path.join(TMP, "ib.yaml")
    with open(cfg, "w") as f:
        f.write("version: 1\ncompany: {name: T, locality: {currency: EUR}}\n"
                "sets_of_books:\n  - {id: b, label: B, type: business, fiscal_year_end: '12-31', folder: B}\n"
                "accounts:\n  - {last4: '5215', name: 'Car loan', set: b, role: loan}\n"
                "  - {last4: '1111', name: 'Geschäftskonto', set: b, role: operating}\n"
                "prior_financials:\n  - set: b\n    chart_of_accounts: {income: [], expenses: ['Café', 'Cafe']}\n")
    outd = os.path.join(TMP, "B", "Beancount")
    r = run(os.path.join(S, "init_beancount.py"), "--config", cfg, "--set", "b", "--out", outd)
    acc = open(os.path.join(outd, "accounts.beancount")).read()
    assert "Liabilities:Loan:CarLoan5215" in acc       # loan role -> liability
    assert "Geschaftskonto1111" in acc                 # transliteration, one token
    assert "collides" in r.stdout                      # Café/Cafe collision warned
    chk = subprocess.run([sys.executable, "-c",
                          "import sys; from beancount import loader; "
                          f"e,err,_=loader.load_file(r'{os.path.join(outd, 'main.beancount')}'); "
                          "sys.exit(1 if err else 0)"], capture_output=True)
    assert chk.returncode == 0                         # scaffold validates
    ok("init_beancount: loan liability, transliteration, collision warning, bean-check")


def test_example_config_contract():
    import yaml
    cfg = yaml.safe_load(open(os.path.join(ROOT, "finance-organizer", "references", "config.example.yaml")))
    assert cfg["claims"]["form_path"].endswith(".csv")
    assert all("ledger_main" in s for s in cfg["sets_of_books"])
    ok("config.example.yaml: csv form_path, every set has ledger_main")


def test_split_scan_hint():
    t = open(os.path.join(S, "split_scan.py")).read()
    assert '{3: "1-2,3", 2: "1,2"}.get(n, "1")' in t   # small-n hint valid, no KeyError
    ok("split_scan: small-PDF hint safe")


def test_build_dashboard():
    d = tempfile.mkdtemp(prefix="fo-dash-")
    os.makedirs(os.path.join(d, ".finance-organizer"))
    os.makedirs(os.path.join(d, "biz"))
    open(os.path.join(d, ".finance-organizer", "config.yaml"), "w").write(
        "version: 1\ncompany:\n  name: T\n  locality: {currency: CAD}\n"
        "ledger: {backend: beancount}\n"
        "sets_of_books:\n"
        "  - {id: biz, label: Biz, type: business, fiscal_year_end: '08-31', folder: biz, ledger_main: biz/main.beancount}\n"
        "  - {id: none, label: NoLedger, type: personal, fiscal_year_end: '12-31', folder: x}\n"
        "modules: {}\n")
    import datetime
    dt = datetime.date.today().replace(day=1).isoformat()
    open(os.path.join(d, "biz", "main.beancount"), "w").write(
        f"{dt} open Assets:Bank\n{dt} open Income:Fees\n{dt} open Expenses:Rent\n"
        f"{dt} * \"x\"\n  Assets:Bank  100.00 CAD\n  Income:Fees\n"
        f"{dt} * \"y\"\n  Expenses:Rent  40.00 CAD\n  Assets:Bank\n"
        f"{dt} * \"eur ignored\"\n  Assets:Bank  5.00 EUR\n  Income:Fees  -5.00 EUR\n")
    r = run(os.path.join(S, "build_dashboard.py"),
            "--config", os.path.join(d, ".finance-organizer", "config.yaml"))
    assert r.returncode == 0, r.stderr
    h = open(os.path.join(d, "Dashboard.html")).read()
    assert "Assets:Bank" in h and "60.00" in h        # 100 - 40, EUR skipped
    assert "none" in r.stdout                        # ledger-less set reported as skipped
    assert "<<<" not in h
    shutil.rmtree(d, ignore_errors=True)
    ok("build_dashboard: beancount set rendered, EUR skipped, ledger-less set skipped")


def preflight():
    """One clear message for missing deps instead of N confusing test failures."""
    missing = []
    for mod, pkg in [("yaml", "pyyaml"), ("openpyxl", "openpyxl"), ("beancount", "beancount")]:
        try:
            __import__(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        print("MISSING DEPENDENCIES: " + ", ".join(missing))
        print("Install them first:")
        print(f"  {sys.executable} -m pip install " + " ".join(missing) + " --break-system-packages")
        print("(drop --break-system-packages if your pip doesn't recognise it)")
        sys.exit(2)


if __name__ == "__main__":
    preflight()
    TMP = tempfile.mkdtemp(prefix="fo-tests-")
    try:
        fails = 0
        for name, fn in sorted((k, v) for k, v in list(globals().items()) if k.startswith("test_")):
            try:
                fn()
            except Exception as e:
                fails += 1
                print(f"FAIL  {name}: {e}")
        print(f"\n{PASS} passed, {fails} failed")
        sys.exit(1 if fails else 0)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
