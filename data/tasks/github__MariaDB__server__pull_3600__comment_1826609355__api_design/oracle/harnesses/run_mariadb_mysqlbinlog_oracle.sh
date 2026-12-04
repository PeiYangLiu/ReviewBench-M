#!/usr/bin/env bash
set -euo pipefail

bin=build-oracle/client/mariadb-binlog
numeric_fixture=mysql-test/std_data/master-bin.000001
gtid_fixture=mysql-test/std_data/mdev29078-mysql-bin.000001

run_binlog()
{
  "$bin" "$@" --result-file=/dev/null 2>&1
}

numeric_reached=$(run_binlog --short-form --start-position=4 \
  --stop-position=98 "$numeric_fixture")
numeric_missing=$(run_binlog --short-form --start-position=4 \
  --stop-position=99 "$numeric_fixture")
gtid_reached=$(run_binlog --short-form --skip-gtid-strict-mode \
  --stop-position=0-1-2 "$gtid_fixture")
gtid_missing=$(run_binlog --short-form --skip-gtid-strict-mode \
  --stop-position=0-1-999 "$gtid_fixture")

test -z "$numeric_reached"
test "$numeric_missing" = \
  "WARNING: Did not reach stop position 99 before end of input"
test -z "$gtid_reached"
test "$gtid_missing" = \
  "WARNING: Did not reach stop position 0-1-999 before end of input"

printf '%s\n' \
  "numeric-reached=quiet" \
  "numeric-missing=$numeric_missing" \
  "gtid-reached=quiet" \
  "gtid-missing=$gtid_missing"
