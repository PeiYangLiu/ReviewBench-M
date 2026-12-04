use futures::StreamExt;
use subxt::backend::legacy::LegacyBackend;
use subxt::backend::rpc::{RawRpcFuture, RawRpcSubscription, RawValue, RpcClient, RpcClientT};
use subxt::backend::Backend;
use subxt::config::SubstrateConfig;

struct MockRpc;

impl RpcClientT for MockRpc {
    fn request_raw<'a>(
        &'a self,
        method: &'a str,
        _params: Option<Box<RawValue>>,
    ) -> RawRpcFuture<'a, Box<RawValue>> {
        Box::pin(async move {
            assert_eq!(method, "state_getStorage");
            Ok(RawValue::from_string("\"0x0102\"".into()).unwrap())
        })
    }

    fn subscribe_raw<'a>(
        &'a self,
        _sub: &'a str,
        _params: Option<Box<RawValue>>,
        _unsub: &'a str,
    ) -> RawRpcFuture<'a, RawRpcSubscription> {
        Box::pin(async move { unreachable!("storage fetch uses a request") })
    }
}

#[tokio::test]
async fn legacy_backend_fetches_storage_value() {
    let backend = LegacyBackend::<SubstrateConfig>::builder().build(RpcClient::new(MockRpc));
    let mut values = backend
        .storage_fetch_values(vec![vec![0xaa]], Default::default())
        .await
        .unwrap();
    let value = values.next().await.unwrap().unwrap();
    assert_eq!(value.key, vec![0xaa]);
    assert_eq!(value.value, vec![1, 2]);
    assert!(values.next().await.is_none());
}
