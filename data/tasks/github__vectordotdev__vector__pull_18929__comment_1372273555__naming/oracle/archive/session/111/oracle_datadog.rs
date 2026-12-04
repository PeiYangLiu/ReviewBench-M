use vector::config::GenerateConfig;
use vector::sinks::datadog::logs::DatadogLogsConfig;

#[test]
fn generated_datadog_logs_configuration_deserializes() {
    let generated = DatadogLogsConfig::generate_config();
    let _: DatadogLogsConfig = generated
        .try_into()
        .expect("deserialize the public generated Datadog logs configuration");
}
