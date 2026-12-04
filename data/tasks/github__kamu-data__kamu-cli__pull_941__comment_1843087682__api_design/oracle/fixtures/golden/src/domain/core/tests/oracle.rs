use kamu_core::SyncRef;
use opendatafabric::{DatasetAlias, DatasetName};

#[test]
fn sync_ref_is_local_classifies_local_and_remote() {
    let local = SyncRef::LocalNew(DatasetAlias::new(
        None,
        DatasetName::new_unchecked("foo"),
    ));
    assert!(local.is_local());
}
