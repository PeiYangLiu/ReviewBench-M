#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/native-header
export HOME=/opt/reviewbench-cache/native-header/home
export PATH=/opt/reviewbench-assets/native-python/bin:/usr/local/bin:/usr/bin:/bin
export TMPDIR=/opt/reviewbench-cache/native-header/tmp
cd /workspace
mkdir -p /opt/reviewbench-cache/native-header/home /opt/reviewbench-cache/native-header/tmp /workspace/.reviewbench/native-header || exit $?
rc=0
python3 /opt/reviewbench-assets/original-native-header/public/native_driver.py --public /opt/reviewbench-assets/original-native-header/public/public.json --private /opt/reviewbench-assets/original-native-header/private/private.json --build-root /opt/reviewbench-cache/native-header --artifacts /workspace/.reviewbench/native-header || rc=$?
exit "$rc"
