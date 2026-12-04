#!/usr/bin/env bash
set -euo pipefail

duckdb=$1
database=build-oracle/chimp-oracle.db
rm -f "$database"

"$duckdb" "$database" -c "
  PRAGMA force_compression='chimp';
  CREATE TABLE values_to_scan AS
    SELECT i,
      CASE WHEN i % 17 = 0 THEN NULL
           ELSE CAST(i % 101 AS DOUBLE) / 8 END AS value
    FROM range(10003) AS values(i);
  CHECKPOINT;
" >/dev/null

result=$("$duckdb" "$database" -csv -noheader -c "
  SELECT count(*),
         count(*) FILTER (WHERE value IS NULL),
         count(*) FILTER (
           WHERE value IS DISTINCT FROM
             CASE WHEN i % 17 = 0 THEN NULL
                  ELSE CAST(i % 101 AS DOUBLE) / 8 END)
  FROM values_to_scan;
")

test "$result" = "10003,589,0"
echo "DuckDB Chimp scan preserved 10,003 persisted floating-point values and nulls"
