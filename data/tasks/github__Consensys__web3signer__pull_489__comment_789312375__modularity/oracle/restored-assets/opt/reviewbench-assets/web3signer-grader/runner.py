"""Execute the original six public Web3Signer acceptance tests on a fresh candidate."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    base = args.spec.parent
    assert spec["schema_version"] == "reviewbench-web3signer-original-execution/v1"
    assert sha(Path("/workspace") / spec["test_source_path"]) == spec["test_source_sha256"]
    original = base / "oracle.init.gradle"
    agent = base / "jacocoagent.jar"
    assert sha(original) == spec["original_init_sha256"]
    assert sha(agent) == spec["jacoco_agent_sha256"]
    directory = Path("/workspace/.oracle/web3signer")
    directory.mkdir(parents=True, exist_ok=True)
    execution = directory / "start.exec"
    text = original.read_text()
    for old, new in {
        "'/oracle-cache/jacocoagent.jar'": repr(str(agent)),
        "'/oracle-cache/m2-mirror'": repr("/opt/reviewbench-assets/legacy-gradle-mirror"),
        "'/task/start.exec'": repr(str(execution)),
    }.items():
        assert text.count(old) == 1
        text = text.replace(old, new)
    init = directory / "oracle.init.gradle"
    init.write_text(text)
    loader = importlib.util.spec_from_file_location("original_web3_junit", base / "reports.py")
    reports = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(reports)
    root = Path("/workspace")
    for path in reports.report_files(root):
        path.unlink()
    command = spec["original_command"]
    for old, new in {
        "/oracle-cache/jacocoagent.jar": str(agent),
        "/oracle-cache/oracle.init.gradle": str(init),
        "/task/start.exec": str(execution),
        "bash ./gradlew": (
            "bash ./gradlew --offline -I "
            "/opt/reviewbench-assets/web3signer-task-support/original-vault.init.gradle"),
    }.items():
        assert command.count(old) == 1
        command = command.replace(old, new)
    env = dict(os.environ)
    env.pop("CI", None)
    env.pop("ORACLE_JCENTER_MIRROR", None)
    argv = ["bash", "-e", "-o", "pipefail", "-c", command]
    result = subprocess.run(argv, cwd=root, env=env)
    observed = reports.read_statuses(reports.report_files(root))
    diagnostics = reports.failure_diagnostics(reports.report_files(root))
    expected = spec["expected_tests"]
    complete = result.returncode == 0 and set(observed) == set(expected)
    tests = [{"id": name, "status": "passed" if complete and observed.get(name) == "PASSED" else "failed"}
             for name in expected]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "schema_version": "reviewbench-exec-test-results/v1", "tests": tests,
        "observed_statuses": observed, "original_exit_code": result.returncode,
        "original_test_source_sha256": spec["test_source_sha256"], "command": argv,
        "failure_diagnostics": diagnostics,
    }, indent=2) + "\n")
    for failure in diagnostics["failures"]:
        print("Original Web3Signer assertion: " + json.dumps(failure), flush=True)
    passed = sum(row["status"] == "passed" for row in tests)
    print(f"Fixed original Web3Signer tests: {passed}/{len(expected)}", flush=True)
    return 0 if passed == len(expected) else (result.returncode or 1)


if __name__ == "__main__":
    raise SystemExit(main())
