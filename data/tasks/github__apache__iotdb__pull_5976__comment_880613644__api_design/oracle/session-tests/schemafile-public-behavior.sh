#!/usr/bin/env bash
set -euo pipefail

mkdir -p .oracle/test-reports
cp /opt/oracle/session-setup/pom.xml pom.xml
cp /opt/oracle/session-setup/tsfile-pom.xml tsfile/pom.xml
cp /opt/oracle/session-setup/antlr-pom.xml antlr/pom.xml
cp /opt/oracle/session-setup/node-commons-pom.xml node-commons/pom.xml
rm -f server/src/test/java/org/apache/iotdb/db/metadata/mtree/schemafile/SchemaFilePublicBehaviorTest.java

if [[ ! -f .oracle/iotdb-exact-build-v1.ok ]]; then
  git diff --cached --quiet
  /opt/maven/bin/mvn -B -ntp -Dstyle.color=never \
    -Djacoco.skip=true -Dmaven.test.skip=true -pl server -am clean install
  /opt/maven/bin/mvn -B -ntp -Dstyle.color=never \
    -f server/pom.xml \
    org.apache.maven.plugins:maven-dependency-plugin:3.6.0:build-classpath \
    -DincludeScope=test -Dmdep.outputFile=/workspace/.oracle/iotdb-dependencies.cp
  touch .oracle/iotdb-exact-build-v1.ok
fi

test -s .oracle/iotdb-dependencies.cp
MODULE_CLASSES="$(find . -path '*/target/classes' -type d ! -path './.oracle/*' | sort | paste -sd: -)"
BASE_CP="server/target/classes:${MODULE_CLASSES}:$(tr -d '\n' < .oracle/iotdb-dependencies.cp)"
RUNTIME_CP="$BASE_CP"
rm -rf .oracle/iotdb-override .oracle/iotdb-test
mkdir -p .oracle/iotdb-override .oracle/iotdb-test

if ! git diff --cached --quiet; then
  /opt/maven/bin/mvn -B -ntp -Dstyle.color=never \
    -Djacoco.skip=true -Dmaven.test.skip=true -pl antlr -am package

  mapfile -t TARGET_SOURCES < /opt/oracle/source-only-compile-closure.sources
  javac -cp ".oracle/iotdb-override:antlr/target/classes:${BASE_CP}" \
    -d .oracle/iotdb-override "${TARGET_SOURCES[@]}"
  RUNTIME_CP=".oracle/iotdb-override:antlr/target/classes:${BASE_CP}"
fi

javac -cp "$RUNTIME_CP" -d .oracle/iotdb-test \
  /opt/oracle/session-tests/SchemaFilePublicBehavior.java
java -cp ".oracle/iotdb-test:${RUNTIME_CP}" \
  org.apache.iotdb.db.metadata.mtree.schemafile.SchemaFilePublicBehavior
printf '%s\n' \
  '<testsuite name="SchemaFilePublicBehavior" tests="1" failures="0" errors="0"><testcase classname="org.apache.iotdb.db.metadata.mtree.schemafile.SchemaFilePublicBehavior" name="persistsStorageGroupIdentityAndTtl"/></testsuite>' \
  > .oracle/test-reports/schemafile-public-behavior.xml
