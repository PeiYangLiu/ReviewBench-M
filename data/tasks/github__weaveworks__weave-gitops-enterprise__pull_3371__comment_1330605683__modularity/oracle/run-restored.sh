#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/gobuild /opt/reviewbench-cache/gomod
export COVERAGE_OUT=/workspace/.reviewbench/coverage.out
export GOCACHE=/opt/reviewbench-cache/gobuild
export GOFLAGS='-mod=readonly -p=2'
export GOMAXPROCS=2
export GOMODCACHE=/opt/reviewbench-cache/gomod
export GOPROXY=file:///opt/reviewbench-assets/goproxy
export GOROOT=/opt/reviewbench-assets/go
export GOSUMDB=off
export GOTMPDIR=/workspace/.reviewbench/tmp
export GOTOOLCHAIN=local
export HOME=/workspace/.reviewbench/home
export PATH=/opt/reviewbench-assets/go-runtime:/opt/reviewbench-assets/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export REVIEWBENCH_GO=/opt/reviewbench-assets/go-runtime/go
export REVIEWBENCH_GO_MODULE_DIR=/workspace
export REVIEWBENCH_GO_SHADOW_DIR=/workspace/.reviewbench/go-module-shadow
export REVIEWBENCH_GO_SHADOW_EDITS=/opt/reviewbench-assets/go-runtime/module-edits.args
export REVIEWBENCH_GO_SUPPORT=/opt/reviewbench-assets/go-support
export REVIEWBENCH_REAL_GO=/opt/reviewbench-assets/go/bin/go
export REVIEWED_PATH=cmd/gitops/app/bootstrap/cmd.go
export SOURCE_ROOT=/workspace
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/tmp /workspace/.reviewbench/home || exit $?
test "$(/opt/reviewbench-assets/go/bin/go version)" = 'go version go1.22.2 linux/amd64' || exit $?
bash /opt/reviewbench-assets/go-runtime/go_oracle_entry.sh bash /opt/reviewbench-assets/go-runtime/setup.sh || exit $?
mkdir -p /workspace/.reviewbench/go-oracle || exit $?
cp -R /opt/reviewbench-assets/go-oracle/. /workspace/.reviewbench/go-oracle/ || exit $?
mkdir -p /workspace/cmd/gitops/app/bootstrap/sessionoracle && if [ -e /workspace/cmd/gitops/app/bootstrap/sessionoracle/session_oracle_test.go ] || [ -L /workspace/cmd/gitops/app/bootstrap/sessionoracle/session_oracle_test.go ]; then cmp -s /workspace/.reviewbench/go-oracle/session_oracle_test.go /workspace/cmd/gitops/app/bootstrap/sessionoracle/session_oracle_test.go; else cp /workspace/.reviewbench/go-oracle/session_oracle_test.go /workspace/cmd/gitops/app/bootstrap/sessionoracle/session_oracle_test.go; fi || exit $?
ln -s /opt/reviewbench-assets/go-support/dependency-stubs /workspace/.reviewbench/go-oracle/dependency-stubs || exit $?
rc=0
bash /opt/reviewbench-assets/go-runtime/go_oracle_entry.sh bash /workspace/.reviewbench/go-oracle/run_oracle.sh /workspace/.reviewbench/coverage.out /workspace/.reviewbench/go-oracle/dependency-stubs/enterprise-credentials || rc=$?
exit "$rc"
