#!/usr/bin/env bash
set -euo pipefail

cmake -S . -B build-oracle -GNinja \
	-DCMAKE_BUILD_TYPE=Debug \
	-DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
	-DCMAKE_CXX_FLAGS="--coverage -O0 -g" \
	-DCMAKE_EXE_LINKER_FLAGS="--coverage" \
	-DES_USE_VCPKG=OFF \
	-DES_USE_SYSTEM_LIBRARIES=ON \
	-DES_USE_OFFSCREEN=OFF \
	-DBUILD_TESTING=ON
