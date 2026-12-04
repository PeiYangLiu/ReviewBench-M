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
mkdir -p /workspace/tests/oracle-session && if [ -e /workspace/tests/oracle-session/Cargo.golden.lock ] || [ -L /workspace/tests/oracle-session/Cargo.golden.lock ]; then cmp -s /opt/reviewbench-assets/sentry-original-session/tests/oracle-session/Cargo.golden.lock /workspace/tests/oracle-session/Cargo.golden.lock; else cp /opt/reviewbench-assets/sentry-original-session/tests/oracle-session/Cargo.golden.lock /workspace/tests/oracle-session/Cargo.golden.lock; fi || exit $?
mkdir -p /workspace/tests/oracle-session && if [ -e /workspace/tests/oracle-session/Cargo.lock ] || [ -L /workspace/tests/oracle-session/Cargo.lock ]; then cmp -s /opt/reviewbench-assets/sentry-original-session/tests/oracle-session/Cargo.lock /workspace/tests/oracle-session/Cargo.lock; else cp /opt/reviewbench-assets/sentry-original-session/tests/oracle-session/Cargo.lock /workspace/tests/oracle-session/Cargo.lock; fi || exit $?
mkdir -p /workspace/tests/oracle-session && if [ -e /workspace/tests/oracle-session/Cargo.toml ] || [ -L /workspace/tests/oracle-session/Cargo.toml ]; then cmp -s /opt/reviewbench-assets/sentry-original-session/tests/oracle-session/Cargo.toml /workspace/tests/oracle-session/Cargo.toml; else cp /opt/reviewbench-assets/sentry-original-session/tests/oracle-session/Cargo.toml /workspace/tests/oracle-session/Cargo.toml; fi || exit $?
mkdir -p /workspace/tests/oracle-session/src && if [ -e /workspace/tests/oracle-session/src/lib.rs ] || [ -L /workspace/tests/oracle-session/src/lib.rs ]; then cmp -s /opt/reviewbench-assets/sentry-original-session/tests/oracle-session/src/lib.rs /workspace/tests/oracle-session/src/lib.rs; else cp /opt/reviewbench-assets/sentry-original-session/tests/oracle-session/src/lib.rs /workspace/tests/oracle-session/src/lib.rs; fi || exit $?
rc=0
python3 /opt/reviewbench-assets/rust-build-tools/session_overlay.py --spec /opt/reviewbench-assets/sentry-session.json --task-id github__getsentry__sentry-rust__pull_479__comment_908614480__duplication --private /opt/reviewbench-assets/sentry-session-private.json || rc=$?
exit "$rc"
