#!/bin/bash
set -e
export REPO_DIR=/workspace
export NUGET_PACKAGES=/opt/nuget
ln -s /workspace /opt/oracle/task/repo
cd /opt/oracle/task
dotnet restore repo/Source/Dafny/Dafny.csproj --nologo -v minimal && dotnet build repo/Source/Dafny/Dafny.csproj --no-restore --nologo -v minimal
