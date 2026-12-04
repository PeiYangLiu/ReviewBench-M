import ClientRuntime
import XCTest

final class WaiterOracleTests: XCTestCase {
    func testSuccessfulOperationReturnsItsResult() async throws {
        let acceptor = WaiterConfiguration<String, String>.Acceptor(
            state: .success,
            matcher: { _, result in
                guard case .success("ORACLE") = result else {
                    return false
                }
                return true
            }
        )

#if ORACLE_GOLDEN
        let config = try WaiterConfiguration(
            acceptors: [acceptor],
            minDelay: 0.001,
            maxDelay: 0.002
        )
        let options = WaiterOptions(maxWaitTime: 1.0, minDelay: 0.001, maxDelay: 0.002)
#else
        let config = try WaiterConfiguration(
            minDelay: 0.001,
            maxDelay: 0.002,
            acceptors: [acceptor]
        )
        let options = WaiterOptions(minDelay: 0.001, maxDelay: 0.002, maxWaitTime: 1.0)
#endif

        let waiter = Waiter(config: config) { input in
            input.uppercased()
        }
        let outcome = try await waiter.waitUntil(options: options, input: "oracle")

        XCTAssertEqual(outcome.attempts, 1)
        XCTAssertEqual(try outcome.result.get(), "ORACLE")
    }
}
