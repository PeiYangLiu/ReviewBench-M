use vector::config::LogNamespace;
use vector::sources::dnstap::DnstapConfig;
use vector_lib::event::{Event, LogEvent};

#[test]
fn default_dnstap_schema_accepts_a_real_event() {
    let record = r#"{"dataType":"Message","dataTypeId":1,"messageType":"ClientQuery","messageTypeId":5,"requestData":{"fullRcode":0,"header":{"aa":false,"ad":true,"anCount":0,"arCount":1,"cd":false,"id":38339,"nsCount":0,"opcode":0,"qdCount":1,"qr":0,"ra":false,"rcode":0,"rd":true,"tc":false},"opt":{"do":false,"ednsVersion":0,"extendedRcode":0,"options":[{"optCode":10,"optName":"Cookie","optValue":"5JiWq4VYa7U="}],"udpPayloadSize":1232},"question":[{"class":"IN","domainName":"whoami.example.org.","questionType":"A","questionTypeId":1}],"rcodeName":"NoError","time":1667909880863224758,"timePrecision":"ns"},"serverId":"oracle","serverVersion":"CoreDNS-1.10.0","socketFamily":"INET","socketProtocol":"UDP","sourceAddress":"0.0.0.0","sourcePort":54782,"time":1667909880863224758,"timePrecision":"ns"}"#;
    let json: serde_json::Value = serde_json::from_str(record).unwrap();
    let event = Event::from(LogEvent::from(vrl::value::Value::from(json)));

    DnstapConfig::default()
        .schema_definition(LogNamespace::Legacy)
        .assert_valid_for_event(&event);
}
