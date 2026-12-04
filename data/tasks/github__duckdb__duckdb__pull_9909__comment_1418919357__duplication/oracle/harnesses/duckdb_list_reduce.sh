#!/usr/bin/env bash
set -euo pipefail

duckdb=$1

sum=$("$duckdb" -csv -noheader -c \
  "SELECT list_reduce([1, 2, 3, 4], (x, y) -> x + y);")
test "$sum" = "10"

joined=$("$duckdb" -csv -noheader -c \
  "SELECT list_reduce(['red', 'green', 'blue'], (x, y) -> x || ':' || y);")
test "$joined" = "red:green:blue"

if "$duckdb" -c "SELECT list_reduce([], (x, y) -> x + y);" \
    >/dev/null 2>&1; then
  exit 1
fi

echo "DuckDB list_reduce preserved numeric, string, and empty-list behavior"
