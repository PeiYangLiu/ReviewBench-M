// swift-tools-version:5.5

import PackageDescription

let package = Package(
    name: "WaiterOracle",
    products: [],
    dependencies: [
        .package(name: "ClientRuntime", path: "../")
    ],
    targets: [
        .testTarget(
            name: "WaiterOracleTests",
            dependencies: [
                .product(name: "ClientRuntime", package: "ClientRuntime")
            ]
        )
    ]
)
