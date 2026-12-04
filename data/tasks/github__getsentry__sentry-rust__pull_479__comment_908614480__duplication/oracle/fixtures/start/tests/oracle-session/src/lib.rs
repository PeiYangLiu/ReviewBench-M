#[cfg(test)]
mod tests {
    use sentry_core::{start_transaction, TransactionContext};

    #[test]
    fn distributed_trace_header_survives_a_child_span() {
        let trace_id = "09e04486820349518ac7b5d2adbf6ba5";
        let headers = [(
            "SenTrY-TRAce",
            "09e04486820349518ac7b5d2adbf6ba5-9cf635fa5b870b3a-1",
        )];
        let transaction = start_transaction(TransactionContext::continue_from_headers(
            "oracle", "oracle", headers,
        ));
        let span = transaction.start_child("oracle", "oracle");
        let (name, value) = span.iter_headers().next().unwrap();

        assert_eq!(name, "sentry-trace");
        assert!(value.starts_with(trace_id));
        assert!(value.ends_with("-1"));
    }
}
