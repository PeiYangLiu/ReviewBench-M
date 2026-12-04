#!/bin/bash
set -e
export REPO_DIR=/workspace
export NUGET_PACKAGES=/opt/nuget
ln -s /workspace /opt/oracle/task/repo
bash /opt/oracle/task/build-adapter.sh
cd /opt/oracle/task
dotnet restore oracle/Oracle.csproj --source /opt/oracle/task/local-nuget --source https://api.nuget.org/v3/index.json --nologo -v minimal && dotnet build oracle/Oracle.csproj --no-restore -m:1 -p:UseSharedCompilation=false -p:TreatWarningsAsErrors=false -p:WarningsAsErrors= -p:NoWarn=CS8600 --nologo -v minimal
