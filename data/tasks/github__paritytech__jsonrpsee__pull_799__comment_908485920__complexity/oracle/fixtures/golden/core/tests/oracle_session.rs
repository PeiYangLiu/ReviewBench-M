use jsonrpsee_core::error::Error;
use jsonrpsee_core::server::rpc_module::RpcModule;
use jsonrpsee_types::error::{CallError, ErrorObject};
use jsonrpsee_types::EmptyParams;

#[tokio::test]
async fn rejected_subscription_returns_public_error() {
    const REJECTED: i32 = -32090;
    let mut module = RpcModule::new(());
    module
        .register_subscription("oracle_sub", "oracle_event", "oracle_unsub", |_, mut sink, _| {
            sink.reject(ErrorObject::owned(REJECTED, "rejected", None::<()>))?;
            Ok(())
        })
        .unwrap();

    let error = module.subscribe("oracle_sub", EmptyParams::new()).await.unwrap_err();
    assert!(matches!(
        error,
        Error::Call(CallError::Custom(error))
            if error.code() == REJECTED && error.message() == "rejected"
    ));
}
