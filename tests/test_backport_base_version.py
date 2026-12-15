#!/usr/bin/env python3
"""Offline tests for trustify_tools/check_backport_base_version.py.

Builds synthetic advisory trees in a temp directory and asserts the checker's
exit code (0 clean, 1 findings, 2 usage failure) and its output lines.
Stdlib only; no network, no fixtures checked in beyond this file.

Run: python3 tests/test_backport_base_version.py
Exits 0 if all tests pass, 1 otherwise.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECKER = REPO_ROOT / "trustify_tools" / "check_backport_base_version.py"


def advisory(*, versions=("21.14.11",), backport_base_version="21.14.11",
             include_versions=True, include_lightwell=True, include_bbv=True):
    affected = {
        "package": {"ecosystem": "Red Hat Lightwell:PyPI", "name": "demo",
                    "purl": "pkg:pypi/demo"},
    }
    if include_versions:
        affected["versions"] = list(versions)
    if include_lightwell:
        lightwell = {"remediated_version": "21.14.11+rhlw.1"}
        if include_bbv:
            lightwell["backport_base_version"] = backport_base_version
        affected["database_specific"] = {"lightwell": lightwell}
    return {"id": "RHLW-TEST-0000", "affected": [affected]}


def run_checker(args):
    return subprocess.run(
        [sys.executable, str(CHECKER), *args],
        capture_output=True, text=True,
    )


def write_advisory(dir_path, name, obj):
    (dir_path / name).write_text(json.dumps(obj))


def main():
    failures = []

    def check(name, proc, want_code, want_in_output):
        output = proc.stdout + proc.stderr
        ok = proc.returncode == want_code and all(s in output for s in want_in_output)
        status = "PASS" if ok else "FAIL"
        print(f"{status}  {name} (exit {proc.returncode}, wanted {want_code})")
        if not ok:
            failures.append(name)
            print(f"     output: {output.strip()}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        d = tmp / "valid"; d.mkdir()
        write_advisory(d, "ok.json", advisory())
        check("valid advisory is clean",
              run_checker(["--dir", str(d)]), 0, ["0 error(s)"])

        d = tmp / "mismatch"; d.mkdir()
        write_advisory(d, "bad.json", advisory(backport_base_version="9.9.9"))
        check("backport_base_version not in versions",
              run_checker(["--dir", str(d)]), 1, ["ERROR", "not in versions"])

        d = tmp / "missing-bbv"; d.mkdir()
        write_advisory(d, "missing-bbv.json", advisory(include_bbv=False))
        check("missing backport_base_version",
              run_checker(["--dir", str(d)]), 1,
              ["ERROR", "missing database_specific.lightwell.backport_base_version"])

        d = tmp / "missing-lightwell"; d.mkdir()
        write_advisory(d, "missing-lightwell.json", advisory(include_lightwell=False))
        check("missing database_specific.lightwell",
              run_checker(["--dir", str(d)]), 1, ["ERROR", "missing database_specific.lightwell"])

        d = tmp / "multi-versions"; d.mkdir()
        write_advisory(d, "multi.json", advisory(versions=("1.0", "2.0"),
                                                 backport_base_version="2.0"))
        check("multiple versions warn but membership passes",
              run_checker(["--dir", str(d)]), 0, ["WARN", "0 error(s)"])

        d = tmp / "missing-versions"; d.mkdir()
        write_advisory(d, "missing-versions.json", advisory(include_versions=False))
        check("missing versions",
              run_checker(["--dir", str(d)]), 1, ["ERROR", "missing or empty versions"])

        d = tmp / "bad-json"; d.mkdir()
        (d / "bad.json").write_text("{ not json")
        check("invalid JSON",
              run_checker(["--dir", str(d)]), 1, ["ERROR", "invalid JSON"])

        check("nonexistent directory is a usage failure",
              run_checker(["--dir", str(tmp / "does-not-exist")]), 2, ["not a directory"])

        d = tmp / "empty"; d.mkdir()
        check("empty directory is a usage failure",
              run_checker(["--dir", str(d)]), 2, ["no JSON files"])

    if failures:
        print(f"\n{len(failures)} test(s) failed: {', '.join(failures)}")
        return 1
    print("\nAll tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
