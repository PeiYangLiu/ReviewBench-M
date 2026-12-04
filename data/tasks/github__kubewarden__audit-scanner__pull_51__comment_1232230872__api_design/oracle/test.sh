#!/bin/sh
set -eu
export PATH=/usr/local/go/bin:/usr/local/bin:/usr/bin:/bin
export GOTOOLCHAIN=local GOMODCACHE=/go/pkg/mod GOCACHE=/tmp/go-build HOME=/tmp/session/home GOTMPDIR=/tmp/go-tmp TMPDIR=/tmp/go-tmp
export COVERAGE_OUT=/tmp/oracle.cover
mkdir -p "$HOME" "$GOTMPDIR"
mkdir -p /workspace/internal/report/sessionoracle
cp /opt/oracle/session_oracle_test.go /workspace/internal/report/sessionoracle/session_oracle_test.go
cd /workspace
exec go test -v -run '^TestSessionMissingPolicyReport$' -count=1 -coverpkg=github.com/kubewarden/audit-scanner/internal/report -coverprofile=/tmp/oracle.cover ./internal/report/sessionoracle
