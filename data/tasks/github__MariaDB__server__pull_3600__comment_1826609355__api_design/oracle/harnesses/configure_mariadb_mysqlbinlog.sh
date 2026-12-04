#!/usr/bin/env bash
set -euo pipefail

cmake -S . -B build-oracle -GNinja \
	-DCMAKE_BUILD_TYPE=Debug \
	-DCMAKE_C_COMPILER_LAUNCHER=ccache \
	-DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
	-DCMAKE_C_FLAGS="--coverage -O0 -g" \
	-DCMAKE_CXX_FLAGS="--coverage -O0 -g" \
	-DCMAKE_EXE_LINKER_FLAGS="--coverage" \
	-DWITHOUT_SERVER=ON \
	-DWITH_UNIT_TESTS=OFF \
	-DWITH_SSL=system \
	-DWITH_ZLIB=system \
	-DWITH_PCRE=system
