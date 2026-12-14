#!/usr/bin/env python3
"""Check that `backport_base_version` matches `versions` in each advisory.

For every affected entry in every JSON file under the advisories directory,
this compares

  affected[].database_specific.lightwell.backport_base_version

against

  affected[].versions

The backported fix applies to the upstream base named by `backport_base_version`,
and OSV records that base as the explicitly-listed `versions` entry. The two
must agree, otherwise the advisory claims to affect a build it wasn't based on.

Checks per affected entry:
  - ERROR if `database_specific.lightwell` or `backport_base_version` is missing.
  - ERROR if `versions` is missing or empty.
  - ERROR if `backport_base_version` is not one of the values in `versions`.
  - WARN  if `versions` lists more than one value (unexpected today; only
          membership can be checked, not exact equality).

Usage:
  check_backport_base_version.py [--dir advisories] [-v]
Exit status: 0 clean, 1 errors found, 2 usage failure.
"""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = REPO_ROOT / "advisories"


def check_file(path):
    """Yield (level, message) findings for one advisory file."""
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        yield "ERROR", f"{path.name}: invalid JSON: {e}"
        return

    affected = data.get("affected")
    if not isinstance(affected, list) or not affected:
        yield "ERROR", f"{path.name}: no affected entries"
        return

    for i, aff in enumerate(affected):
        where = path.name if len(affected) == 1 else f"{path.name} affected[{i}]"
        lightwell = (aff.get("database_specific") or {}).get("lightwell")
        if not isinstance(lightwell, dict):
            yield "ERROR", f"{where}: missing database_specific.lightwell"
            bbv = None
        else:
            bbv = lightwell.get("backport_base_version")
            if bbv is None:
                yield "ERROR", f"{where}: missing database_specific.lightwell.backport_base_version"

        versions = aff.get("versions")
        if not versions:
            yield "ERROR", f"{where}: missing or empty versions"
            continue

        if len(versions) > 1:
            yield "WARN", f"{where}: versions lists {len(versions)} values {versions}; checking membership only"

        if bbv is not None and bbv not in versions:
            yield "ERROR", f"{where}: backport_base_version {bbv!r} not in versions {versions}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=DEFAULT_DIR,
                    help=f"advisories directory (default: {DEFAULT_DIR})")
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="also print one OK line per checked affected entry")
    args = ap.parse_args()

    if not args.dir.is_dir():
        print(f"not a directory: {args.dir}", file=sys.stderr)
        return 2

    files = sorted(args.dir.glob("*.json"))
    if not files:
        print(f"no JSON files in {args.dir}", file=sys.stderr)
        return 2

    errors = warnings = checked = 0
    for path in files:
        findings = list(check_file(path))
        try:
            checked += len(json.loads(path.read_text()).get("affected", []))
        except json.JSONDecodeError:
            pass
        for level, msg in findings:
            print(f"  {level:5} {msg}")
            if level == "ERROR":
                errors += 1
            else:
                warnings += 1
        if args.verbose and not findings:
            print(f"  OK    {path.name}")

    print(f"\nChecked {len(files)} advisory file(s), {checked} affected entr{'y' if checked == 1 else 'ies'}: "
          f"{errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
