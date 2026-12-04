#!/bin/sh
set -eu
export PATH=/usr/local/go/bin:/usr/local/bin:/usr/bin:/bin
export GOTOOLCHAIN=local GOMODCACHE=/go/pkg/mod GOCACHE=/tmp/go-build HOME=/tmp/session/home GOTMPDIR=/tmp/go-tmp TMPDIR=/tmp/go-tmp
export COVERAGE_OUT=/tmp/oracle.cover
mkdir -p "$HOME" "$GOTMPDIR"
mkdir -p /workspace/runtime/compilers/rillv1/sessionoracle
cp /opt/oracle/session_oracle_test.go /workspace/runtime/compilers/rillv1/sessionoracle/session_oracle_test.go
cd /workspace
exec go test -v -run '^TestSessionLocalFileModelInvalidation$' -count=1 -coverpkg=github.com/rilldata/rill/runtime/compilers/rillv1 -coverprofile=/tmp/oracle.cover ./runtime/compilers/rillv1/sessionoracle
