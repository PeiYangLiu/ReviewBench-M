#!/bin/sh
set -eu
export PATH=/usr/local/go/bin:/usr/local/bin:/usr/bin:/bin
export GOTOOLCHAIN=local GOMODCACHE=/go/pkg/mod GOCACHE=/tmp/go-build HOME=/tmp/session/home GOTMPDIR=/tmp/go-tmp TMPDIR=/tmp/go-tmp
export COVERAGE_OUT=/tmp/oracle.cover
mkdir -p "$HOME" "$GOTMPDIR"
mkdir -p /workspace/sessionoracle
cp /opt/oracle/session_oracle_test.go /workspace/sessionoracle/session_oracle_test.go
cd /workspace
exec go test -v -run '^TestSessionRootPostRunWithNonTerminalWriter$' -count=1 -coverpkg=github.com/mongodb/mongocli/internal/cli/root/mongocli -coverprofile=/tmp/oracle.cover ./sessionoracle
