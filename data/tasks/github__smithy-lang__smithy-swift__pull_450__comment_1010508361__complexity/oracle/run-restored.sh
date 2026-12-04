#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/smithy-build
export GIT_CONFIG_GLOBAL=/opt/reviewbench-cache/smithy-build/home/.gitconfig
export HOME=/opt/reviewbench-cache/smithy-build/home
export PATH=/opt/reviewbench-assets/smithy-python/bin:/opt/reviewbench-assets/smithy-original/public/bin:/usr/local/swift/usr/bin:/usr/local/bin:/usr/bin:/bin
export TMPDIR=/opt/reviewbench-cache/smithy-build/tmp
cd /workspace
mkdir -p /opt/reviewbench-cache/smithy-build/home /opt/reviewbench-cache/smithy-build/tmp /workspace/.reviewbench/smithy/artifacts || exit $?
rc=0
python3 /opt/reviewbench-assets/smithy-original/private/grader_entry.py --public /opt/reviewbench-assets/smithy-original/public/public.json --private /opt/reviewbench-assets/smithy-original/private/private.json --source /workspace --build-root /opt/reviewbench-cache/smithy-build --artifacts /workspace/.reviewbench/smithy/artifacts || rc=$?
exit "$rc"
