#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/gradle
export GRADLE_OPTS='-Dorg.gradle.workers.max=4 -Dorg.gradle.java.installations.auto-download=false'
export GRADLE_USER_HOME=/opt/reviewbench-cache/gradle
export HOME=/workspace/.reviewbench/home
export JAVA_TOOL_OPTIONS='-Duser.home=/workspace/.reviewbench/home -XX:ActiveProcessorCount=4'
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/home /workspace/.reviewbench/tmp || exit $?
if [ ! -f /opt/reviewbench-cache/gradle/.reviewbench-seed-2cd8e1a09ef7141b23ccf6cdee88fa065417a39e7ba6709ae6821c874a116d74 ]; then cp -a /opt/reviewbench-assets/legacy-gradle-downloads/. /opt/reviewbench-cache/gradle && touch /opt/reviewbench-cache/gradle/.reviewbench-seed-2cd8e1a09ef7141b23ccf6cdee88fa065417a39e7ba6709ae6821c874a116d74; fi || exit $?
test "$(cat /workspace/gradle/wrapper/gradle-wrapper.jar.sha256)" = 2db75c40782f5e8ba1fc278a5574bab070adccb2d21ca5a6e5ed840888448046 && cp /opt/reviewbench-assets/solr-wrapper/gradle-wrapper.jar /workspace/gradle/wrapper/gradle-wrapper.jar || exit $?
if [ ! -f /opt/reviewbench-cache/gradle/.reviewbench-graph-seed-d5f43a3a128633b3e5a62eaeee4eb54ba0e1813f991a21196d6f6cb6e46d77f8 ]; then cp -a /opt/reviewbench-assets/resolved-original-gradle-graph/gradle-downloads/. /opt/reviewbench-cache/gradle && touch /opt/reviewbench-cache/gradle/.reviewbench-graph-seed-d5f43a3a128633b3e5a62eaeee4eb54ba0e1813f991a21196d6f6cb6e46d77f8; fi || exit $?
rc=0
python3 /opt/reviewbench-assets/original-gradle31-35-grader/runner.py --spec /opt/reviewbench-assets/original-gradle31-35-grader/spec.json --output /workspace/.oracle/original-gradle31-35/results.json || rc=$?
exit "$rc"
