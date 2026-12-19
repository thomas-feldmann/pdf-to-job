// swift-tools-version:5.9
// Only for the tests: "swift test" checks the part without a user interface, also on Linux.
// The app itself is built with PDFtoJob.xcodeproj.
import PackageDescription

let package = Package(
    name: "Core",
    platforms: [.iOS(.v17), .macOS(.v14)],
    targets: [
        .target(name: "Core", path: "PDFtoJob/Core"),
        .testTarget(name: "CoreTests", dependencies: ["Core"], path: "Tests"),
    ]
)
