use std::sync::Arc;

use bytes::Bytes;
use parquet::file::writer::SerializedFileWriter;
use parquet::schema::parser::parse_message_type;

fn parquet_bytes() -> Bytes {
    let schema = parse_message_type(
        "message oracle_schema { REQUIRED INT32 value; }",
    )
    .unwrap();
    let mut output = Vec::new();
    let writer = SerializedFileWriter::new(
        &mut output,
        Arc::new(schema),
        Default::default(),
    )
    .unwrap();
    writer.close().unwrap();
    Bytes::from(output)
}

use std::ops::Range;

use futures::future::BoxFuture;
use futures::FutureExt;
use parquet::arrow::async_reader::{MetadataFetch, MetadataLoader};
use parquet::errors::Result;

struct MemoryFetch(Bytes);

impl MetadataFetch for MemoryFetch {
    fn fetch(&mut self, range: Range<usize>) -> BoxFuture<'_, Result<Bytes>> {
        let bytes = self.0.slice(range);
        async move { Ok(bytes) }.boxed()
    }
}

#[tokio::test]
async fn metadata_loader_reads_plain_footer() {
    let bytes = parquet_bytes();
    let loader = MetadataLoader::load(
        MemoryFetch(bytes.clone()),
        bytes.len(),
        Some(bytes.len()),
    )
    .await
    .unwrap();
    let metadata = loader.finish();

    assert_eq!(metadata.file_metadata().num_rows(), 0);
    assert_eq!(metadata.file_metadata().schema_descr().num_columns(), 1);
}
