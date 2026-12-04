#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/sbt /opt/reviewbench-cache/yarn
export AWS_CLI_V1_EXECUTABLE=/opt/reviewbench-assets/elasticmq-aws/bin/aws1
export AWS_CLI_V2_EXECUTABLE=/opt/reviewbench-assets/elasticmq-aws/bin/aws
export CI=true
export COURSIER_CACHE=/opt/reviewbench-cache/sbt/.cache/coursier
export COURSIER_PARALLEL_DOWNLOAD_COUNT=2
export HADOOP_USER_NAME=reviewbench
export HOME=/workspace/.reviewbench/jvm/home
export JAVA_TOOL_OPTIONS='-Duser.home=/workspace/.reviewbench/jvm/home -XX:ActiveProcessorCount=2 -Xmx3g'
export JVM_OPTS='-Xms256m -Xmx3g -Xss2m -XX:ActiveProcessorCount=2'
export LOGNAME=reviewbench
export MAVEN_OPTS='-Xmx3g -XX:ActiveProcessorCount=2'
export PATH=/opt/reviewbench-assets/elasticmq-aws/bin:/opt/reviewbench-assets/node16/bin:/opt/reviewbench-assets/yarn/bin:/opt/java/openjdk/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export SBT_OPTS='-Dsbt.boot.directory=/opt/reviewbench-cache/sbt/.sbt/boot -Dsbt.global.base=/opt/reviewbench-cache/sbt/global -Dsbt.ivy.home=/opt/reviewbench-cache/sbt/ivy -Dsbt.log.noformat=true -Dsbt.supershell=false -Dsbt.server.autostart=false -Dsbt.task.cpus=2 -Dsbt.coursier.parallel-downloads=2 -Dsbt.offline=true'
export SPARK_USER=reviewbench
export TERM=dumb
export TMPDIR=/workspace/.reviewbench/tmp
export USER=reviewbench
export YARN_CACHE_FOLDER=/opt/reviewbench-cache/yarn
cd /workspace
mkdir -p /workspace/.reviewbench/jvm/home /workspace/.reviewbench/tmp || exit $?
python3 /opt/reviewbench-assets/elasticmq-cache-entry/elasticmq_cache_entry.py /opt/reviewbench-assets/elasticmq-cache-entry/manifest.json || exit $?
if [ ! -f /opt/reviewbench-cache/yarn/.elasticmq-yarn-seeded ]; then cp -a /opt/reviewbench-assets/elasticmq-yarn-seed/. /opt/reviewbench-cache/yarn/ && touch /opt/reviewbench-cache/yarn/.elasticmq-yarn-seeded; fi || exit $?
mkdir -p "$HOME" && printf '%s\n' 'yarn-offline-mirror "/opt/reviewbench-assets/ui-dependencies/mirror"' > "$HOME/.yarnrc" || exit $?
rc=0
python3 /opt/reviewbench-assets/jvm-tests/runner.py --spec /opt/reviewbench-assets/jvm-tests/spec.json --output /workspace/.oracle/reviewbench-results.json || rc=$?
exit "$rc"
