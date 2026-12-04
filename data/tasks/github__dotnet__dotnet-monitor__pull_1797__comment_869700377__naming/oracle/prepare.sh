#!/bin/bash
set -e
export REPO_DIR=/workspace
export NUGET_PACKAGES=/opt/nuget
ln -s /workspace /opt/oracle/task/repo
bash /opt/oracle/task/host-adapter.sh
cd /opt/oracle/task/repo
dotnet restore src/Tests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests.csproj -p:NoWarn=NU1603%3B1591%3BSYSLIB0045 --nologo -v minimal && dotnet build src/Tests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests.csproj --no-restore -p:NoWarn=NU1603%3B1591%3BSYSLIB0045 -p:RunAnalyzers=false --nologo -v minimal
