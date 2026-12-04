#!/usr/bin/env bash
set -euo pipefail

task=$1
definition=
if [[ "${ORACLE_VARIANT}" == start ]]; then
  rm -rf build-oracle
  if [[ "${task}" == 65 ]]; then
    definition=GOOGLE_CLOUD_ORACLE_TASK65_EXACT
  elif [[ "${task}" == 67 ]]; then
    definition=GOOGLE_CLOUD_ORACLE_TASK67_EXACT
  fi
fi

export CCACHE_BASEDIR=$PWD
cmake -S . -B build-oracle -GNinja \
  -DBUILD_TESTING=OFF \
  -DGOOGLE_CLOUD_CPP_ENABLE:STRING= \
  -DGOOGLE_CLOUD_CPP_ENABLE_GRPC=OFF \
  -DGOOGLE_CLOUD_CPP_ENABLE_REST=OFF \
  -DGOOGLE_CLOUD_CPP_ENABLE_EXAMPLES=OFF \
  -DCMAKE_PROJECT_INCLUDE="$(dirname "$0")/google_cloud_resumable_stream.cmake" \
  -DGOOGLE_CLOUD_ORACLE_HARNESS="$(dirname "$0")/google_cloud_resumable_stream.cpp" \
  -DGOOGLE_CLOUD_ORACLE_DEFINITION:STRING="${definition}" \
  >/dev/null
cmake --build build-oracle --target google_cloud_resumable_stream_oracle -j4
