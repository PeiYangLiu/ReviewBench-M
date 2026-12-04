#!/bin/sh
set -eu
export PATH=/usr/local/go/bin:/usr/local/bin:/usr/bin:/bin
export GOTOOLCHAIN=local GOMODCACHE=/go/pkg/mod GOCACHE=/tmp/go-build HOME=/tmp/session/home GOTMPDIR=/tmp/go-tmp TMPDIR=/tmp/go-tmp
export COVERAGE_OUT=/tmp/oracle.cover
mkdir -p "$HOME" "$GOTMPDIR"
mkdir -p /workspace/backend/sessionoracle
cp /opt/oracle/session_oracle_test.go /workspace/backend/sessionoracle/session_oracle_test.go
cd /workspace/backend
exec /usr/local/go/bin/go test -v -run '^TestSessionEmptyCredentialUpdate$' -count=1 -coverpkg=github.com/asgardeo/thunder/internal/user -coverprofile=/tmp/oracle.cover ./sessionoracle
