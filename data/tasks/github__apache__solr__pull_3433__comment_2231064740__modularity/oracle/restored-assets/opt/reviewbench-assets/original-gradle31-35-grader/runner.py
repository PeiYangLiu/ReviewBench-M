"""Execute unchanged original fixed commands and preserve complete raw JUnit evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def xml_files(workspace, roots):
    found = set()
    for name in roots:
        root = workspace / name
        assert root.resolve().is_relative_to(workspace.resolve())
        found.update(p for p in root.rglob("*.xml") if p.is_file() and not p.is_symlink())
    return sorted(found)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    base, workspace = args.spec.parent, Path("/workspace")
    assert spec["schema_version"] == "reviewbench-original-gradle31-35-execution/v1"
    assert spec["expected_count"] == {"solr31": 215, "hibernate35": 4}[spec["case"]]
    expected = spec["expected_tests"]
    assert len(expected) == len(set(expected)) == spec["expected_count"]
    source_manifest = base / "test-source-manifest.json"
    assert sha(source_manifest) == spec["test_source_manifest_sha256"]
    for name, digest in json.loads(source_manifest.read_text()).items():
        assert sha(workspace / name) == digest, "original assertion source changed: " + name
    original_init, agent = base / "oracle.init.gradle", base / "jacocoagent.jar"
    assert sha(original_init) == spec["original_init_sha256"] and sha(agent) == spec["jacoco_agent_sha256"]
    output = args.output.parent
    output.mkdir(parents=True, exist_ok=True)
    coverage = output / "start.exec"
    text = original_init.read_text()
    for old, new in {
        "'/oracle-cache/jacocoagent.jar'": repr(str(agent)),
        "'/oracle-cache/m2-mirror'": repr("/opt/reviewbench-assets/legacy-gradle-mirror"),
        "'/task/start.exec'": repr(str(coverage)),
    }.items():
        assert text.count(old) == 1
        text = text.replace(old, new)
    local_init = output / "oracle.init.gradle"
    local_init.write_text(text)
    original = spec["original_command"]
    assert original.count("bash ./gradlew") == 1
    command = original.replace("bash ./gradlew", "bash ./gradlew --offline")
    if "/oracle-cache/oracle.init.gradle" in command:
        assert command.count("/oracle-cache/oracle.init.gradle") == 1
        command = command.replace("/oracle-cache/oracle.init.gradle", str(local_init))
    else:
        # The retained historical execute.py appends this instrumentation to
        # its Solr command even though the release command stores only the selector.
        assert spec["case"] == "solr31"
        command += " -I " + str(local_init)
    command += (
        " -I /opt/reviewbench-assets/legacy-gradle-public/mirror.init.gradle"
        " -I /opt/reviewbench-assets/exact-gradle-dependencies/delta.init.gradle"
        " -I /opt/reviewbench-assets/resolved-original-gradle-graph/graph.init.gradle"
    )
    for file in xml_files(workspace, spec["report_roots"]):
        file.unlink()
    environment = dict(os.environ)
    environment.pop("CI", None)
    environment.pop("ORACLE_JCENTER_MIRROR", None)
    started = time.time()
    argv = ["bash", "-e", "-o", "pipefail", "-c", command]
    process = subprocess.run(argv, cwd=workspace, env=environment)
    observed, raw, inventory, failures = {}, [], [], []
    for file in xml_files(workspace, spec["report_roots"]):
        relative = file.relative_to(workspace).as_posix()
        assert file.stat().st_mtime >= started - 2, "stale original XML report"
        copied = output / "original-xml" / relative
        copied.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, copied)
        inventory.append({"path": "original-xml/" + relative, "sha256": sha(copied)})
        for case in ET.parse(file).getroot().iter("testcase"):
            method = case.get("name", "")
            if method.endswith("()"):
                method = method[:-2]
            ident = case.get("classname", "") + "#" + method
            assert ident not in observed, "non-bijective or duplicate original test identity: " + ident
            status = ("FAILED" if any(case.find(tag) is not None for tag in ("failure", "error"))
                      else "SKIPPED" if case.find("skipped") is not None else "PASSED")
            observed[ident] = status
            raw.append({"raw_id": case.get("classname", "") + "#" + case.get("name", ""),
                        "id": ident, "status": status})
            for tag in ("failure", "error"):
                for failure in case.findall(tag):
                    failures.append({"id": ident, "type": failure.get("type", ""),
                                     "message": failure.get("message", ""), "text": failure.text or ""})
    complete = process.returncode == 0 and set(observed) == set(expected)
    tests = [{"id": name, "status": "passed" if complete and observed.get(name) == "PASSED" else "failed"}
             for name in expected]
    result = {
        "schema_version": "reviewbench-exec-test-results/v1", "tests": tests,
        "observed_statuses": observed, "raw_test_id_mapping": raw, "raw_xml": inventory,
        "original_exit_code": process.returncode, "original_command": original, "command": argv,
        "observed_count": len(observed), "expected_count": spec["expected_count"],
        "failures": failures, "test_source_manifest_sha256": spec["test_source_manifest_sha256"],
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for failure in failures[:20]:
        print("Original Gradle assertion: " + json.dumps(failure), flush=True)
    passed = sum(row["status"] == "passed" for row in tests)
    print("Fixed original Gradle tests: " + str(passed) + "/" + str(len(expected)), flush=True)
    return 0 if passed == len(expected) else (process.returncode or 1)


if __name__ == "__main__":
    raise SystemExit(main())
