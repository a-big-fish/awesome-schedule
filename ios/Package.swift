// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "AwesomeScheduleCore",
    platforms: [
        .iOS(.v17),
        .macOS(.v14),
    ],
    products: [
        .library(name: "AwesomeScheduleCore", targets: ["AwesomeScheduleCore"]),
    ],
    targets: [
        .target(
            name: "AwesomeScheduleCore",
            path: "Sources/AwesomeScheduleCore"
        ),
        .testTarget(
            name: "AwesomeScheduleCoreTests",
            dependencies: ["AwesomeScheduleCore"],
            path: "Tests/AwesomeScheduleCoreTests",
            resources: [.copy("Fixtures")]
        ),
    ]
)
