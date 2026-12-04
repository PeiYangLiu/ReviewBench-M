cargo +1.85.0 test --locked -p parquet --no-default-features --features arrow,async --test oracle_session metadata_loader_reads_plain_footer -- --nocapture
