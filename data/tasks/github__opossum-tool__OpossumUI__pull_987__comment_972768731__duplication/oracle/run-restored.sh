#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
export CI=true
export COREPACK_ENABLE_NETWORK=0
export COREPACK_ENABLE_PROJECT_SPEC=0
export FORCE_COLOR=0
export HOME=/workspace/.reviewbench/home
export HUSKY=0
export NODE_OPTIONS=--max-old-space-size=1536
export NODE_PATH=/workspace/node_modules
export PATH=/opt/reviewbench-assets/node/bin:/opt/reviewbench-assets/yarn-manager/bin:/workspace/node_modules/.bin:/usr/local/bin:/usr/bin:/bin
export TMPDIR=/workspace/.reviewbench/tmp
export VITEST_MAX_FORKS=2
export VITEST_MAX_THREADS=2
export VITEST_MIN_FORKS=1
export VITEST_MIN_THREADS=1
cd /workspace
mkdir -p /workspace/.reviewbench/tmp /workspace/.reviewbench/home || exit $?
test "$(node --version)" = v18.20.8 && test "$(node /opt/reviewbench-assets/yarn-manager/bin/yarn.js --version)" = 1.22.22 || exit $?
if test -f /opt/reviewbench-assets/legacy-yarn-golden/tool/select.cjs; then node /opt/reviewbench-assets/legacy-yarn-golden/tool/select.cjs /opt/reviewbench-assets/legacy-yarn-start/tool/transport.cjs /opt/reviewbench-assets/legacy-yarn-start/payload /opt/reviewbench-assets/legacy-yarn-golden/tool/transport.cjs /opt/reviewbench-assets/legacy-yarn-golden/payload /workspace; else node /opt/reviewbench-assets/legacy-yarn-start/tool/transport.cjs /opt/reviewbench-assets/legacy-yarn-start/payload /workspace; fi || exit $?
rc=0
/workspace/node_modules/.bin/react-scripts test --watchAll=false src/Frontend/Components/ProjectStatisticsPopup/__tests__/ProjectStatisticsPopup.test.tsx --runInBand --setupFilesAfterEnv=./setupTests.ts --coverage --collectCoverageFrom=src/Frontend/Components/ProjectStatisticsPopup/project-statistics-popup-helpers.ts || rc=$?
exit "$rc"
