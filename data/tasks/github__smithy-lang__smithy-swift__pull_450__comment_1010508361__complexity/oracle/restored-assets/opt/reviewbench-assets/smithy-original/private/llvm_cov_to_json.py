#!/usr/bin/env python3

import json
import os
import sys


source, target, output = sys.argv[1:4]
target = os.path.realpath(target)
covered = set()

with open(source, encoding="utf-8") as handle:
    report = json.load(handle)

for dataset in report.get("data", []):
    for entry in dataset.get("files", []):
        if os.path.realpath(entry.get("filename", "")) != target:
            continue
        for segment in entry.get("segments", []):
            if len(segment) >= 4 and segment[2] > 0 and segment[3]:
                covered.add(int(segment[0]))

with open(output, "w", encoding="utf-8") as handle:
    json.dump(
        {
            "target": target,
            "covered_lines": sorted(covered),
            "coverage_backend": "llvm-cov",
        },
        handle,
        sort_keys=True,
    )
