// swift-tools-version: 6.2
import Foundation
import PackageDescription

let fluidAudio: Package.Dependency
let fluidAudioIdentity: String
if let source = ProcessInfo.processInfo.environment["FLUID_AUDIO_SOURCE"] {
    fluidAudio = .package(path: source, traits: [])
    fluidAudioIdentity = URL(fileURLWithPath: source).lastPathComponent
} else {
    fluidAudio = .package(
        url: "https://github.com/FluidInference/FluidAudio.git",
        revision: "84f3724aa6fd7b53cb90360270acdf0276665fb4", // v0.18.5
        traits: []
    )
    fluidAudioIdentity = "FluidAudio"
}

let package = Package(
    name: "MacParakeetWorker",
    platforms: [.macOS(.v14)],
    products: [.executable(name: "parakeet-worker", targets: ["ParakeetWorker"])],
    dependencies: [fluidAudio],
    targets: [
        .executableTarget(
            name: "ParakeetWorker",
            dependencies: [.product(name: "FluidAudio", package: fluidAudioIdentity)]
        )
    ]
)
