#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
export CI=true
export DOTNET_CLI_HOME=/workspace/.reviewbench/dotnet-home
export DOTNET_CLI_TELEMETRY_OPTOUT=1
export DOTNET_HOST_PATH=/opt/reviewbench-dotnet6/dotnet
export DOTNET_MULTILEVEL_LOOKUP=0
export DOTNET_NOLOGO=1
export DOTNET_PROCESSOR_COUNT=2
export DOTNET_ROOT=/opt/reviewbench-dotnet6
export DOTNET_ROOT_X64=/opt/reviewbench-dotnet6
export DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1
export MSBUILDDISABLENODEREUSE=1
export NUGET_PACKAGES=/workspace/.reviewbench/nuget
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/tmp /workspace/.reviewbench/dotnet-home || exit $?
python3 /opt/reviewbench-assets/csharp-original-sdk6/entry.py --spec /opt/reviewbench-assets/csharp-original-sdk6/spec.json --workspace /workspace --mode grade-build || exit $?
rc=0
cd /workspace/.reviewbench/sdk6-grading && /opt/reviewbench-dotnet6/dotnet run --project oracle/Oracle.csproj --no-restore --no-build --nologo || rc=$?
exit "$rc"
