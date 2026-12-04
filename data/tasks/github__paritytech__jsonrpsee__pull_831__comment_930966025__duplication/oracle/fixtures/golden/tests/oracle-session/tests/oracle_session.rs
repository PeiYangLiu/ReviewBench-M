use hyper::{Body, Client, Request, StatusCode};
use jsonrpsee_http_server::{HttpServerBuilder, RpcModule};
use serde_json::{json, Value};

#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn public_http_server_round_trip() {
    let server = HttpServerBuilder::default()
        .build("127.0.0.1:0")
        .await
        .expect("bind HTTP server");
    let address = server.local_addr().expect("server address");
    let mut module = RpcModule::new(());
    module
        .register_method("oracle", |_, _| Ok("stable"))
        .expect("register public method");
    let handle = server.start(module).expect("start HTTP server");

    let request = Request::post(format!("http://{address}"))
        .header("content-type", "application/json")
        .body(Body::from(
            r#"{"jsonrpc":"2.0","method":"oracle","id":7}"#,
        ))
        .expect("build request");
    let response = Client::new()
        .request(request)
        .await
        .expect("HTTP response");
    assert_eq!(response.status(), StatusCode::OK);
    let body = hyper::body::to_bytes(response.into_body())
        .await
        .expect("response body");
    let payload: Value = serde_json::from_slice(&body).expect("JSON response");
    assert_eq!(payload, json!({"jsonrpc":"2.0","result":"stable","id":7}));

    handle.stop().expect("stop server").await.expect("join server");
}
