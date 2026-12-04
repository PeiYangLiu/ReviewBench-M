#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/gradle
export GRADLE_OPTS='-Dorg.gradle.workers.max=4 -Dorg.gradle.java.installations.auto-download=false'
export GRADLE_USER_HOME=/opt/reviewbench-cache/gradle
export HOME=/workspace/.reviewbench/legacy-gradle-home
export JAVA_TOOL_OPTIONS='-Duser.home=/workspace/.reviewbench/legacy-gradle-home -XX:ActiveProcessorCount=4'
export ORACLE_INDEX=41
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/legacy-gradle-home /workspace/.reviewbench/tmp || exit $?
if [ ! -f /opt/reviewbench-cache/gradle/.reviewbench-seed-d17879443b46c93db1ee2e31b0ce23db769270c1b75f94bd72b2973823aeafde ]; then cp -a /opt/reviewbench-assets/legacy-gradle-downloads/. /opt/reviewbench-cache/gradle && touch /opt/reviewbench-cache/gradle/.reviewbench-seed-d17879443b46c93db1ee2e31b0ce23db769270c1b75f94bd72b2973823aeafde; fi || exit $?
rc=0
python3 /opt/reviewbench-assets/legacy-gradle-grader/runner.py --spec /opt/reviewbench-assets/legacy-gradle-grader/spec.json --output /workspace/.oracle/reviewbench-results.json || rc=$?
exit "$rc"
