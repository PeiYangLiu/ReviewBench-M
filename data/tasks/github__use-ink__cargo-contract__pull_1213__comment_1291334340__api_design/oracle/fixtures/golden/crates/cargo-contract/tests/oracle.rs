use std::process::Command;

#[test]
fn instantiate_salt_is_parsed_then_reports_error() {
    let exe = env!("CARGO_BIN_EXE_cargo-contract");
    let output = Command::new(exe)
        .args(["contract", "instantiate", "--suri", "//Alice", "--salt", "0x00", "/nonexistent.contract"])
        .output()
        .expect("spawn cargo-contract");
    assert!(!output.status.success(), "instantiate with a missing artifact must fail");
    let combined = format!(
        "{}{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(
        combined.contains("nonexistent.contract") || combined.to_lowercase().contains("metadata"),
        "expected an artifact/metadata error, got: {combined}"
    );
}
