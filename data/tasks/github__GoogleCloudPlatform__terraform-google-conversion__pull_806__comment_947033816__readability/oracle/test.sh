#!/bin/sh
set -eu
export PATH=/usr/local/go/bin:/usr/local/bin:/usr/bin:/bin
export GOTOOLCHAIN=local GOMODCACHE=/go/pkg/mod GOCACHE=/tmp/go-build HOME=/tmp/session/home GOTMPDIR=/tmp/go-tmp TMPDIR=/tmp/go-tmp
export COVERAGE_OUT=/tmp/oracle.cover
mkdir -p "$HOME" "$GOTMPDIR"
mkdir -p /workspace/cai2hcl/sessionoracle
cp /opt/oracle/session_oracle_test.go /workspace/cai2hcl/sessionoracle/session_oracle_test.go
cd /workspace
exec go test -v -run '^TestSessionUnsupportedAssetIsIgnored$' -count=1 -coverpkg=github.com/GoogleCloudPlatform/terraform-google-conversion/v2/cai2hcl -coverprofile=/tmp/oracle.cover ./cai2hcl/sessionoracle
