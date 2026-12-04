#!/bin/bash
cp -a /opt/oracle/restored-assets/. /
export CI=true
export DOTNET_CLI_HOME=/workspace/.reviewbench/dotnet-home
export DOTNET_CLI_TELEMETRY_OPTOUT=1
export DOTNET_NOLOGO=1
export DOTNET_PROCESSOR_COUNT=4
export DOTNET_ROLL_FORWARD=Major
export DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1
export MSBUILDDISABLENODEREUSE=1
export NUGET_HTTP_CACHE_PATH=/workspace/.reviewbench/nuget-http
export NUGET_PACKAGES=/workspace/.reviewbench/nuget
export TMPDIR=/workspace/.reviewbench/tmp
cd /workspace
mkdir -p /workspace/.reviewbench/tmp /workspace/.reviewbench/dotnet-home || exit $?
mkdir -p /workspace/.reviewbench/csharp-project && cp -R /opt/reviewbench-assets/csharp-project-tests/. /workspace/.reviewbench/csharp-project && dotnet /opt/reviewbench-assets/csharp-stage/CandidateStage.dll /workspace /workspace/.reviewbench/csharp-project/repo 8.0.425 '' || exit $?
mkdir -p /workspace/.reviewbench/nuget && cp -R /opt/reviewbench-assets/csharp-nuget/packages/. /workspace/.reviewbench/nuget/ || exit $?
cp -R /opt/reviewbench-assets/csharp-project-tests/tests/. /workspace/.reviewbench/csharp-project/repo/ || exit $?
set -euo pipefail; test "$(sha256sum /opt/reviewbench-assets/csharp-project-tests/private-setup.sh | cut -d' ' -f1)" = 2e05517a0c7847ce0c3c60e57399a292c280245ce702c0aab295eb4f32aaae4a; test "$(sha256sum /workspace/.reviewbench/csharp-project/repo/src/Tests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests/TestHostHelper.cs | cut -d' ' -f1)" = 1bcabbe60c7cac5a8d5111c2c50e9e34b67152d8fb560474a20f352990534397; before=$(sha256sum /workspace/.reviewbench/csharp-project/repo/src/Tools/dotnet-monitor/ServiceCollectionExtensions.cs); REPO_DIR=/workspace/.reviewbench/csharp-project/repo bash /opt/reviewbench-assets/csharp-project-tests/private-setup.sh; test "$before" = "$(sha256sum /workspace/.reviewbench/csharp-project/repo/src/Tools/dotnet-monitor/ServiceCollectionExtensions.cs)"; after=$(sha256sum /workspace/.reviewbench/csharp-project/repo/src/Tests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests/TestHostHelper.cs | cut -d' ' -f1); case "$after" in 1bcabbe60c7cac5a8d5111c2c50e9e34b67152d8fb560474a20f352990534397|391cf11644aae02f7fe0736dfcdd0134ad3116aef4ab0009865abc15cb0f7f65) ;; *) echo 'C# private setup output differs from the declared Oracle input' >&2; exit 2;; esac; printf 'CSHARP_PRIVATE_SETUP adapter=2e05517a0c7847ce0c3c60e57399a292c280245ce702c0aab295eb4f32aaae4a helper=%s\n' "$after" || exit $?
cd /workspace/.reviewbench/csharp-project/repo && dotnet restore src/Tests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests.csproj -p:NoWarn=NU1603%3B1591%3BSYSLIB0045 --nologo -v minimal --disable-parallel -p:NuGetAudit=false --source /opt/reviewbench-assets/csharp-nuget/feed && dotnet build src/Tests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests.csproj --no-restore -p:NoWarn=NU1603%3B1591%3BSYSLIB0045 -p:RunAnalyzers=false --nologo -v minimal -p:NuGetAudit=false -m:1 -p:UseSharedCompilation=false -nr:false || exit $?
rc=0
cd /workspace/.reviewbench/csharp-project/repo && dotnet test src/Tests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests.csproj --no-restore --no-build -f net7.0 --filter FullyQualifiedName~CollectionRuleDefaultsTests --nologo -v minimal || rc=$?
exit "$rc"
