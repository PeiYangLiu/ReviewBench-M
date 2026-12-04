#!/usr/bin/env bash
set -euo pipefail

repo="${REPO_DIR:?}"
test_helper="$repo/src/Tests/Microsoft.Diagnostics.Monitoring.Tool.UnitTests/TestHostHelper.cs"

if ! grep -q 'ConfigureCustomShortcuts' "$repo/src/Tools/dotnet-monitor/ServiceCollectionExtensions.cs"; then
  sed -i '/ConfigureCustomShortcuts/d' "$test_helper"
fi
