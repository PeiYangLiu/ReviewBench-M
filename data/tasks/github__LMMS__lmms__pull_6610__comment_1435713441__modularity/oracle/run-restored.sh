#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/ccache
export CCACHE_BASEDIR=/workspace
export CCACHE_COMPRESS=1
export CCACHE_DIR=/opt/reviewbench-cache/ccache
export CCACHE_MAXSIZE=1G
export CMAKE_BUILD_PARALLEL_LEVEL=4
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export ORACLE_ARTIFACT_DIR=/workspace/.reviewbench/native/artifacts/task
export ORACLE_ROOT=/workspace/.reviewbench/native
export ORACLE_VARIANT=candidate
export SOURCE_DATE_EPOCH=0
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/tmp /workspace/.reviewbench/native/artifacts/task /workspace/.reviewbench/native/cache || exit $?
ln -s /opt/reviewbench-assets/native/harnesses /workspace/.reviewbench/native/harnesses || exit $?
python3 /opt/reviewbench-assets/native-api-entry.py --spec /opt/reviewbench-assets/native-api-grader.json --phase prepare || exit $?
rc=0
python3 /opt/reviewbench-assets/native-api-entry.py --spec /opt/reviewbench-assets/native-api-grader.json --phase run || rc=$?
exit "$rc"
