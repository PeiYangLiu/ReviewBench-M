#!/bin/bash
set -euo pipefail
export PATH=/usr/local/cargo/bin:/usr/local/bin:$PATH
export CARGO_BUILD_JOBS=2
export CARGO_NET_OFFLINE=true
export TMPDIR=/tmp
export RUSTUP_HOME=/usr/local/rustup
variant="${1:-start}"
case "$variant" in start|golden) ;; *) echo "Expected explicit start or golden adapter" >&2; exit 125;; esac
cd /workspace
/usr/local/bin/python /opt/oracle/install.py "$variant"
cd /workspace
bash "/opt/oracle/prepare.$variant.sh"
exec bash "/opt/oracle/command.$variant.sh"
