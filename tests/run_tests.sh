#!/usr/bin/env bash
# Run the finance-organizer regression tests. Every audit finding from 2026-07 is
# encoded here — run before ANY release, and add a test with every fix.
#
#   bash tests/run_tests.sh
#
# Needs python3 with pyyaml, openpyxl, beancount (pip install <pkg> --break-system-packages).
set -e
cd "$(dirname "$0")/.."
echo "== compile all scripts =="
for f in finance-organizer/scripts/*.py finance-organizer-brock/scripts/*.py; do
  python3 -m py_compile "$f"
done
echo "ok"
echo "== regression tests =="
python3 tests/test_finance_organizer.py
echo "== package freshness (only if .plugin files exist) =="
for z in finance-organizer-*.plugin; do
  [ -f "$z" ] || continue
  d=$(mktemp -d)
  unzip -qo "$z" -d "$d"
  inner=$(ls "$d")
  if diff -rq -x "__pycache__" "$d/$inner" "$inner" >/dev/null; then
    echo "ok: $z matches the source tree"
  else
    echo "STALE: $z does not match the source tree — rebuild it"; exit 1
  fi
  rm -rf "$d"
done
echo
echo "All checks passed."
