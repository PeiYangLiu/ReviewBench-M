#!/bin/bash
set -e
export REPO_DIR=/workspace
export NUGET_PACKAGES=/opt/nuget
ln -s /workspace /opt/oracle/task/repo
git -C /workspace apply /opt/oracle/task/sdk-adapter.patch
cd /opt/oracle/task/repo
dotnet restore test/ReverseProxy.Tests/Yarp.ReverseProxy.Tests.csproj --nologo -v minimal && dotnet build test/ReverseProxy.Tests/Yarp.ReverseProxy.Tests.csproj --no-restore -f net8.0 --nologo -v minimal
