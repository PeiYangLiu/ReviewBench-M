#!/usr/bin/env python3
"""Execute the fixed JVM command and preserve its original JUnit test IDs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

REPORT_GLOBS = [
    "**/target/surefire-reports/*.xml", "**/target/failsafe-reports/*.xml",
    "**/target/test-reports/*.xml", "**/build/test-results/**/*.xml",
    ".oracle/test-reports/*.xml", ".oracle/test-results/*.xml",
]


def report_files(workspace):
    return sorted({path for pattern in REPORT_GLOBS for path in workspace.glob(pattern)
                   if ".reviewbench" not in path.relative_to(workspace).parts
                   and not path.is_symlink() and path.is_file()})


def read_reports(paths):
    observed = {}
    for path in paths:
        root = ET.parse(path).getroot()
        for case in root.iter("testcase"):
            ident = case.get("classname", "") + "#" + case.get("name", "")
            passed = all(case.find(tag) is None for tag in ("failure", "error", "skipped"))
            observed[ident] = observed.get(ident, True) and passed
    return observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    workspace = Path.cwd()
    for path in report_files(workspace):
        path.unlink()
    result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", spec["command"]], cwd=workspace)
    observed = read_reports(report_files(workspace))
    tests = [{"id": name, "status": "passed" if result.returncode == 0 and observed.get(name) else "failed"}
             for name in spec["expected_tests"]]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"schema_version": "reviewbench-exec-test-results/v1", "tests": tests}, indent=2))
    print("Fixed JVM tests: " + str(sum(item["status"] == "passed" for item in tests)) + "/" + str(len(tests)))
    return 0 if tests and all(item["status"] == "passed" for item in tests) else (result.returncode or 1)


if __name__ == "__main__":
    raise SystemExit(main())
