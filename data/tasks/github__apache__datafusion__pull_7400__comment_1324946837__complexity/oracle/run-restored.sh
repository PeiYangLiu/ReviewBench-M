#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/cargo /opt/reviewbench-cache/rust-build /opt/reviewbench-cache/target
export CARGO_BUILD_JOBS=4
export CARGO_HOME=/opt/reviewbench-cache/cargo
export CARGO_INCREMENTAL=0
export CARGO_NET_OFFLINE=true
export CARGO_PROFILE_DEV_DEBUG=0
export CARGO_PROFILE_TEST_DEBUG=0
export CARGO_TARGET_DIR=/opt/reviewbench-cache/target
export CARGO_TERM_COLOR=never
export GIT_COMMIT=reviewbench-hard-oracle
export GIT_DIRTY=false
export PATH=/opt/reviewbench-assets/rust/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PROTOC_INCLUDE=/usr/include
export RUSTC=/opt/reviewbench-assets/rust/bin/rustc
export RUSTFLAGS=--cap-lints=allow
export RUST_BACKTRACE=1
export RUST_BUILD_DOCKER=1
export SKIP_WASM_BUILD=1
export SOURCE_TIMESTAMP=0
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/tmp || exit $?
mkdir -p /workspace/tests/oracle-datafusion && cp /opt/reviewbench-assets/rust-tests/tests/oracle-datafusion/Cargo.toml /workspace/tests/oracle-datafusion/Cargo.toml || exit $?
mkdir -p /workspace/tests/oracle-datafusion && cp /opt/reviewbench-assets/rust-tests/tests/oracle-datafusion/Cargo.lock /workspace/tests/oracle-datafusion/Cargo.lock || exit $?
mkdir -p /workspace/tests/oracle-datafusion/tests && cp /opt/reviewbench-assets/rust-tests/tests/oracle-datafusion/tests/oracle_spill.rs /workspace/tests/oracle-datafusion/tests/oracle_spill.rs || exit $?
rc=0
python3 /opt/reviewbench-assets/rust-build-tools/locks.py --spec /opt/reviewbench-assets/rust-build-spec.json --task-id github__apache__datafusion__pull_7400__comment_1324946837__complexity --cwd tests/oracle-datafusion -- cargo --offline --config 'source.crates-io.replace-with="reviewbench-vendor"' --config 'source.reviewbench-vendor.directory="/opt/reviewbench-assets/vendor"' test --locked --test oracle_spill grouped_aggregate_spills_and_returns_every_group -- --nocapture || rc=$?
exit "$rc"
