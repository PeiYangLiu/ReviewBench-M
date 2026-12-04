#!/bin/sh
set -eu
export PATH=/usr/local/go/bin:/usr/local/bin:/usr/bin:/bin
export GOTOOLCHAIN=local GOMODCACHE=/go/pkg/mod GOCACHE=/tmp/go-build HOME=/tmp/session/home GOTMPDIR=/tmp/go-tmp TMPDIR=/tmp/go-tmp
export COVERAGE_OUT=/tmp/oracle.cover
mkdir -p "$HOME" "$GOTMPDIR"
mkdir -p /workspace/cmd/gitops/app/bootstrap/sessionoracle
cp /opt/oracle/session_oracle_test.go /workspace/cmd/gitops/app/bootstrap/sessionoracle/session_oracle_test.go
cd /workspace
exec bash /opt/oracle/run_oracle.sh /tmp/oracle.cover /opt/oracle/dependency-stubs/enterprise-credentials
