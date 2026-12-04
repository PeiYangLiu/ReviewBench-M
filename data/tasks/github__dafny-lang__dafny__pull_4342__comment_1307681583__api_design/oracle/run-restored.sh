#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
mkdir -p /opt/reviewbench-cache/original-csharp-cli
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
export NUGET_PACKAGES=/opt/reviewbench-cache/original-csharp-cli/nuget
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/tmp /workspace/.reviewbench/dotnet-home || exit $?
python3 /opt/reviewbench-assets/original-csharp-cli/entry.py --spec /opt/reviewbench-assets/original-csharp-cli/spec.json --workspace /workspace --mode grade-build || exit $?
rc=0
cd /opt/reviewbench-cache/original-csharp-cli/grading && /opt/reviewbench-dotnet6/dotnet run --project repo/Source/Dafny/Dafny.csproj --no-restore --no-build -- verify oracle/sample.dfy --default-function-opacity autoRevealDependencies || rc=$?
exit "$rc"
