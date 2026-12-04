#!/bin/bash
mkdir -p /opt/reviewbench-cache/gradle
export GRADLE_OPTS='-Dorg.gradle.workers.max=4 -Dorg.gradle.java.installations.auto-download=false'
export GRADLE_USER_HOME=/opt/reviewbench-cache/gradle
export HOME=/workspace/.reviewbench/home
export JAVA_TOOL_OPTIONS='-Duser.home=/workspace/.reviewbench/home -XX:ActiveProcessorCount=4'
export LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libnss_wrapper.so
export NSS_WRAPPER_GROUP=/workspace/.reviewbench/nss/group
export NSS_WRAPPER_PASSWD=/workspace/.reviewbench/nss/passwd
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/home /workspace/.reviewbench/tmp || exit $?
env -u LD_PRELOAD -u NSS_WRAPPER_PASSWD -u NSS_WRAPPER_GROUP python3 /opt/reviewbench-assets/web3signer-support/bootstrap.py || exit $?
if [ ! -f /opt/reviewbench-cache/gradle/.reviewbench-seed-0dd9c26132997cfdbe7ac09ba8a331dc5a7fbade1a8882afac32af10110820e3 ]; then cp -a /opt/reviewbench-assets/legacy-gradle-downloads/. /opt/reviewbench-cache/gradle && touch /opt/reviewbench-cache/gradle/.reviewbench-seed-0dd9c26132997cfdbe7ac09ba8a331dc5a7fbade1a8882afac32af10110820e3; fi || exit $?
rc=0
python3 /opt/reviewbench-assets/web3signer-grader/runner.py --spec /opt/reviewbench-assets/web3signer-grader/spec.json --output /workspace/.oracle/web3signer-results.json || rc=$?
exit "$rc"
