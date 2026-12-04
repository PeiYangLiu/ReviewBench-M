use std::sync::Arc;

use kamu_core::SyncRef;
use opendatafabric::{DatasetAlias, DatasetName, DatasetRef};
use url::Url;

#[test]
fn sync_ref_is_local_classifies_local_and_remote() {
    let local = SyncRef::Local(DatasetRef::Alias(DatasetAlias::new(
        None,
        DatasetName::new_unchecked("foo"),
    )));
    assert!(local.is_local());

    let remote = SyncRef::Remote(Arc::new(Url::parse("http://example.com/").unwrap()));
    assert!(!remote.is_local());
}
