"""Run the original Swift Waiter oracle and llvm-cov converter against the entire current candidate."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--public", type=Path, required=True)
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--build-root", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    args = parser.parse_args()
    config, private = (json.loads(path.read_text()) for path in (args.public, args.private))
    for item in private["bindings"]:
        if hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("original private input digest differs")
    spec = importlib.util.spec_from_file_location("smithy_public_builder", config["builder"])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    extras = {name: (Path(private["session_root"]) / name).read_bytes() for name in private["session_files"]}
    args.artifacts.mkdir(parents=True, exist_ok=True)
    llvm_json = args.artifacts / "candidate-1.llvm.json"
    coverage = args.artifacts / "coverage-candidate-1.json"
    llvm_json.unlink(missing_ok=True)
    coverage.unlink(missing_ok=True)
    records = []
    mode = None
    with module.prepared(config, args.source, args.build_root, extra_files=extras, role="grader") as state:
        # Neither the requested calibration variant nor prior test outcomes enter this decision.
        mode = module.public_initializer_mode(Path(state["mirror"]))
        macro = ["-Xswiftc", "-DORACLE_GOLDEN"] if mode == "golden" else []
        command = ["swift", "test", "--package-path", str(Path(state["mirror"]) / "oracle-package"),
                   "--enable-code-coverage", *macro, "--filter", "WaiterOracleTests",
                   *module.swift_options(state)]
        started = time.monotonic()
        result = subprocess.run(command)
        code = result.returncode
        records.append({"command": command, "exit_status": code, "seconds": round(time.monotonic() - started, 3)})
        if code == 0:
            profiles = list(Path(state["build_dir"]).rglob("default.profdata"))
            binaries = [p for p in Path(state["build_dir"]).rglob("*PackageTests.xctest") if p.is_file()]
            if len(profiles) != 1 or len(binaries) != 1:
                raise ValueError("original coverage profile/test binary is not unique in this fresh job")
            command = ["/usr/bin/llvm-cov", "export", str(binaries[0]), "-instr-profile", str(profiles[0])]
            with llvm_json.open("xb") as stream:
                code = subprocess.run(command, stdout=stream).returncode
            records.append({"command": command, "exit_status": code})
            if code == 0:
                command = ["python3", private["converter"], str(llvm_json),
                           str(Path(state["mirror"]) / "Packages/ClientRuntime/Sources/Waiters/WaiterRetryer.swift"),
                           str(coverage)]
                code = subprocess.run(command).returncode
                records.append({"command": command, "exit_status": code})
        state.update(commands=records, exit_status=code, public_initializer_mode=mode)
    shutil.copy2(Path(state["task_dir"]) / "last-build.json", args.artifacts / "build-copy.json")
    (args.artifacts / "original-oracle-command.json").write_text(json.dumps({
        "commands": records, "exit_status": code, "source_unchanged": state["source_unchanged"],
        "mirror_unchanged": state["mirror_unchanged"], "public_initializer_mode": mode,
        "selection_uses_test_results": False, "original_private_input_bindings": private["bindings"],
    }, indent=2) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
