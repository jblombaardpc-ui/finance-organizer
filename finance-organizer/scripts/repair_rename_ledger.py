#!/usr/bin/env python3
"""repair_rename_ledger.py — realign hand-appended rows in a File Rename Ledger.csv.

Rows sometimes get appended by hand (or by an agent in a hurry) in ad-hoc column
layouts instead of the canonical 8-column header
(timestamp, action, fiscal_year, original_path, original_name, md5, new_path, notes).
Those rows are not merely short — their values sit in the WRONG columns, so
name-based dedup in dedup_check.py silently misses the files they record.

This script rewrites each malformed row into the canonical 8 columns. It only ever
MOVES a value from one column to another (plus two derivations that are read
straight out of the data: original_name from a full original_path, and fiscal_year
from the new_path). It never invents an action, md5 or note.

Recognised malformed layouts
----------------------------
  S6a  ts, original_name, new_name, new_path,  md5, action        (6 cols)
       ...with the new_path slot holding a NOTE instead when the action deletes.
  S6b  ts, action, original_name, md5, new_path, notes            (6 cols)
  S4a  ts, original_name, new_name, new_path                      (4 cols)
  S4b  ts, original_path_or_name, new_path, notes                 (4 cols)
  S9   a canonical row whose unquoted notes field was split on commas (>8 cols)

Usage:
  repair_rename_ledger.py --ledger <csv> [--apply] [--report <md>]

Without --apply it is a dry run and prints what it would change.
A .bak-<timestamp> copy is written beside the ledger before any change.
"""
import argparse, csv, os, re, shutil, sys, datetime

HEADER = ["timestamp", "action", "fiscal_year", "original_path",
          "original_name", "md5", "new_path", "notes"]

MD5_RE = re.compile(r"^[0-9a-f]{32}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?$")
# The full vocabulary observed in the wild, not just the canonical subset — a
# narrow set makes check() false-flag rows it should pass.
ACTIONS = {"move", "copy", "file", "rename", "generate", "folder-rename",
           "dedupe-delete", "delete", "split", "reorg", "note", "review",
           "create", "move-out", "skip-duplicate", "replace", "split-move",
           "split-file", "supersede", "dedup-delete", "park"}
# Actions whose row records a REMOVAL, so the slot that normally holds new_path
# holds an explanatory note instead. "dedup-delete" is a typo variant seen in
# real ledgers; keep it here or its rows get their note filed as a path.
DELETE_ACTIONS = {"dedupe-delete", "dedup-delete", "delete", "skip-duplicate"}
FY_RE = re.compile(r"(?:^|/)(FY\d{4})/")
CY_RE = re.compile(r"(?:^|/)(20\d{2})/")


class Disagreement(Exception):
    """The row's action and its shape imply different repairs — refuse to guess."""


def is_md5(v):
    return bool(MD5_RE.match((v or "").strip()))


def base(p):
    return os.path.basename((p or "").strip().rstrip("/"))


def fiscal_year_from(path):
    """Read the year out of the new_path. Derivation, not invention."""
    p = path or ""
    m = FY_RE.search(p)
    if m:
        return m.group(1)
    m = CY_RE.search(p)
    if m:
        return m.group(1)
    return ""


def split_original(v):
    """A value in the 'original' slot is either a bare filename or a full path."""
    v = (v or "").strip()
    if "/" in v:
        return v, base(v)
    return "", v


def classify(r):
    n = len(r)
    if n > 8:
        return "S9"
    if n == 6:
        return "S6b" if (r[1] or "").strip() in ACTIONS else "S6a"
    if n == 4:
        # S4a carries a redundant new_name in slot 2 that is exactly the
        # basename of the full path in slot 3. Otherwise slot 2 is the new_path
        # and slot 3 is free-text notes.
        f2, f3 = (r[2] or "").strip(), (r[3] or "").strip()
        # S4a is identified by slot 2 being a BARE filename (S4b holds the
        # new_path there, which always contains a separator). Testing slot 3 for
        # a "/" is not enough: S4b notes often contain one, e.g. "was in Banking/".
        if f2 and "/" not in f2 and "/" in f3:
            # only trust the S4a reading when the redundant name really matches;
            # a near-miss (typo, truncation) must NOT fall through to S4b, which
            # would file the real path as notes.
            return "S4a" if base(f3) == f2 else None
        return "S4b"
    return None


def repair(r, shape):
    ts = (r[0] or "").strip()
    if shape == "S9":
        # canonical row, notes split on unquoted commas -> rejoin the tail
        out = list(r[:7]) + [", ".join(x.strip() for x in r[7:])]
        return out
    if shape == "S6a":
        orig_name, new_name, slot3, md5, action = (
            r[1].strip(), r[2].strip(), r[3].strip(), r[4].strip(), r[5].strip())
        # Decide note-vs-path STRUCTURALLY as well as by action name, so an
        # unfamiliar deleting action cannot quietly file a note as a path.
        looks_like_path = "/" in slot3
        if action in DELETE_ACTIONS and not looks_like_path:
            new_path, notes = "", slot3      # slot3 is the deletion note
        elif action not in DELETE_ACTIONS and looks_like_path:
            new_path, notes = slot3, ""
        elif not slot3:
            new_path, notes = "", ""
        else:
            # action and shape disagree — refuse rather than guess
            raise Disagreement(
                f"action {action!r} vs slot3 {'path-like' if looks_like_path else 'note-like'}: {slot3[:60]!r}")
        op, on = split_original(orig_name)
        if new_name and new_path and base(new_path) != new_name:
            # unexpected: keep the stray value rather than drop it
            notes = (notes + " " if notes else "") + f"[repair: new_name was '{new_name}']"
        return [ts, action, fiscal_year_from(new_path), op, on, md5, new_path, notes]
    if shape == "S6b":
        action, orig, md5, slot4, notes = (
            r[1].strip(), r[2].strip(), r[3].strip(), r[4].strip(), r[5].strip())
        # Same structural guard as S6a: a deleting action's "new_path" slot may
        # hold the deletion note (there is no new path). Never file a note as a path.
        looks_like_path = "/" in slot4
        if action in DELETE_ACTIONS and slot4 and not looks_like_path:
            if notes:
                raise Disagreement(
                    f"delete action {action!r} has a note-like slot4 {slot4[:40]!r} AND notes {notes[:40]!r}")
            new_path, notes = "", slot4
        elif action in DELETE_ACTIONS and looks_like_path:
            raise Disagreement(f"delete action {action!r} vs path-like new_path {slot4[:60]!r}")
        elif action not in DELETE_ACTIONS and slot4 and not looks_like_path:
            raise Disagreement(f"action {action!r} vs note-like new_path {slot4[:60]!r}")
        else:
            new_path = slot4
        op, on = split_original(orig)
        return [ts, action, fiscal_year_from(new_path), op, on, md5, new_path, notes]
    if shape == "S4a":
        orig, new_name, new_path = r[1].strip(), r[2].strip(), r[3].strip()
        op, on = split_original(orig)
        return [ts, "", fiscal_year_from(new_path), op, on, "", new_path, ""]
    if shape == "S4b":
        orig, new_path, notes = r[1].strip(), r[2].strip(), r[3].strip()
        # No action column in this layout, so the only evidence is shape: the
        # new_path slot must look like a path. A note there is refused, never filed.
        if new_path and "/" not in new_path:
            raise Disagreement(f"S4b new_path slot is note-like: {new_path[:60]!r}")
        op, on = split_original(orig)
        return [ts, "", fiscal_year_from(new_path), op, on, "", new_path, notes]
    raise ValueError("unhandled shape " + str(shape))


def check(orig, fixed, shape):
    """Fail loudly rather than write a row we cannot justify."""
    errs = []
    if len(fixed) != 8:
        errs.append(f"width {len(fixed)} != 8")
    if not TS_RE.match(fixed[0]):
        errs.append(f"timestamp {fixed[0]!r}")
    if fixed[1] and fixed[1] not in ACTIONS:
        errs.append(f"action {fixed[1]!r}")
    if fixed[5] and not is_md5(fixed[5]):
        errs.append(f"md5 {fixed[5]!r}")
    # no value may be silently dropped
    kept = fixed + [base(x) for x in fixed if x]
    for v in (x.strip() for x in orig):
        if not v:
            continue
        if v in kept or base(v) in kept:
            continue
        if any(v in c for c in fixed if c):
            continue
        errs.append(f"value dropped: {v[:60]!r}")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--report", default="")
    a = ap.parse_args()

    with open(a.ledger, newline="") as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != HEADER:
        print(f"SKIP {a.ledger}: unexpected header", file=sys.stderr)
        return 1

    changes, failures = [], []
    out = [rows[0]]
    for i, r in enumerate(rows[1:], start=1):
        if len(r) == 8:
            out.append(r)
            continue
        shape = classify(r)
        if shape is None:
            failures.append((i, r, [f"unrecognised layout, width {len(r)}"]))
            out.append(r)
            continue
        try:
            fixed = repair(r, shape)
        except Disagreement as e:
            failures.append((i, r, [str(e)]))
            out.append(r)
            continue
        errs = check(r, fixed, shape)
        if errs:
            failures.append((i, r, errs))
            out.append(r)
        else:
            changes.append((i, shape, r, fixed))
            out.append(fixed)

    print(f"{a.ledger}: {len(changes)} repairable, {len(failures)} failed")
    for i, r, errs in failures:
        print(f"  FAIL row{i}: {errs} :: {r}")

    if a.report and changes:
        with open(a.report, "a") as fh:
            fh.write(f"\n### `{a.ledger}` — {len(changes)} rows\n\n")
            for i, shape, o, n in changes:
                fh.write(f"**row {i}** ({shape})\n\n```\nBEFORE: {o}\nAFTER:  {n}\n```\n\n")

    if a.apply and changes and not failures:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M")
        shutil.copy2(a.ledger, f"{a.ledger}.bak-{stamp}")
        with open(a.ledger, "w", newline="") as f:
            csv.writer(f).writerows(out)
        print(f"  APPLIED (backup: {os.path.basename(a.ledger)}.bak-{stamp})")
    elif a.apply and failures:
        print("  NOT APPLIED — resolve the failures first.")
    # Non-zero whenever a row could not be repaired, so a caller (or a scheduled
    # run) can tell "clean" from "still broken" without parsing the output.
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
