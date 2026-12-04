use std::sync::Arc;

use datafusion::arrow::array::{Array, Int64Array};
use datafusion::arrow::datatypes::{DataType, Field, Schema};
use datafusion::arrow::record_batch::RecordBatch;
use datafusion::execution::memory_pool::GreedyMemoryPool;
use datafusion::execution::runtime_env::{RuntimeConfig, RuntimeEnv};
use datafusion::prelude::{SessionConfig, SessionContext};

#[tokio::test]
async fn grouped_aggregate_spills_and_returns_every_group() {
    const ROWS: usize = 20_000;

    let schema = Arc::new(Schema::new(vec![
        Field::new("key", DataType::Int64, false),
        Field::new("value", DataType::Int64, false),
    ]));
    let batch = RecordBatch::try_new(
        schema,
        vec![
            Arc::new(Int64Array::from_iter_values(0..ROWS as i64)),
            Arc::new(Int64Array::from(vec![1_i64; ROWS])),
        ],
    )
    .expect("build aggregate input");

    let runtime = Arc::new(
        RuntimeEnv::new(
            RuntimeConfig::new()
                .with_memory_pool(Arc::new(GreedyMemoryPool::new(256 * 1024))),
        )
        .expect("create constrained runtime"),
    );
    let config = SessionConfig::new()
        .with_batch_size(1024)
        .with_target_partitions(1);
    let context = SessionContext::with_config_rt(config, runtime);
    context
        .register_batch("oracle_input", batch)
        .expect("register aggregate input");

    let batches = context
        .sql("SELECT key, SUM(value) AS total FROM oracle_input GROUP BY key")
        .await
        .expect("plan grouped aggregate")
        .collect()
        .await
        .expect("execute spilling grouped aggregate");

    assert_eq!(
        batches.iter().map(RecordBatch::num_rows).sum::<usize>(),
        ROWS
    );
    for batch in batches {
        let totals = batch
            .column(1)
            .as_any()
            .downcast_ref::<Int64Array>()
            .expect("SUM(value) should be Int64");
        assert_eq!(totals.null_count(), 0);
        assert!(totals.values().iter().all(|value| *value == 1));
    }
}
