import CoreML
import Darwin
import FluidAudio
import Foundation

private let maxPCMBytes = 60 * 16_000 * 2
private let maxLineBytes = ((maxPCMBytes + 2) / 3) * 4 + 128

private struct Request: Decodable {
    let audio: String
}

private struct Response: Encodable {
    var ready: Bool? = nil
    var text: String? = nil
    var error: String? = nil
}

private enum InputLine {
    case data(Data)
    case oversized
}

private struct LineReader {
    private var buffer = Data()
    private var chunk = [UInt8](repeating: 0, count: 32_768)

    mutating func next() throws -> InputLine? {
        var line = Data()
        var oversized = false
        while true {
            let newline = buffer.firstIndex(of: 10)
            let end = newline ?? buffer.endIndex
            if !oversized {
                if buffer.distance(from: buffer.startIndex, to: end) <= maxLineBytes - line.count {
                    line.append(buffer[..<end])
                } else {
                    oversized = true
                }
            }
            if let newline {
                buffer.removeSubrange(...newline)
                return oversized ? .oversized : .data(line)
            }
            buffer.removeAll(keepingCapacity: true)
            let count = chunk.withUnsafeMutableBytes {
                Darwin.read(STDIN_FILENO, $0.baseAddress, $0.count)
            }
            if count == 0 {
                return oversized ? .oversized : (line.isEmpty ? nil : .data(line))
            }
            if count < 0 {
                if errno == EINTR { continue }
                throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
            }
            buffer.append(contentsOf: chunk.prefix(count))
        }
    }
}

@main
struct Worker {
    static func main() async {
        let args = CommandLine.arguments
        guard args.count == 3, args[1] == "--model-dir", !args[2].isEmpty else {
            diagnostic("Usage: parakeet-worker --model-dir DIRECTORY")
            exit(2)
        }

        // Keep unexpected dependency output off the line protocol as well.
        let protocolFD = dup(STDOUT_FILENO)
        guard protocolFD >= 0, dup2(STDERR_FILENO, STDOUT_FILENO) >= 0 else {
            diagnostic("Could not isolate worker stdout.")
            exit(1)
        }
        let output = FileHandle(fileDescriptor: protocolFD, closeOnDealloc: true)
        let encoder = JSONEncoder()
        func send(_ response: Response) throws {
            var data = try encoder.encode(response)
            data.append(10)
            try output.write(contentsOf: data)
        }

        AppLogger.minimumLevel = .error
        AppLogger.mirrorsToConsole = false
        do {
            let config = MLModelConfiguration()
            config.computeUnits = .cpuOnly
            let models = try AsrModels.loadLocal(
                from: URL(fileURLWithPath: args[2], isDirectory: true),
                version: .v3, configuration: config, encoderComputeUnits: .cpuAndNeuralEngine
            )
            let manager = AsrManager(models: models)
            let decoderLayers = await manager.decoderLayerCount
            try send(Response(ready: true))

            let decoder = JSONDecoder()
            var reader = LineReader()
            while let input = try reader.next() {
                guard case .data(let line) = input else {
                    try send(Response(error: "Request exceeds the 60-second audio limit."))
                    continue
                }
                guard let request = try? decoder.decode(Request.self, from: line),
                      let pcm = Data(base64Encoded: request.audio), !pcm.isEmpty,
                      pcm.count <= maxPCMBytes, pcm.count.isMultiple(of: 2) else {
                    try send(Response(error: "Expected base64 mono 16 kHz PCM16 audio, up to 60 seconds."))
                    continue
                }

                let response: Response
                do {
                    var state = try TdtDecoderState(decoderLayers: decoderLayers)
                    let result = try await manager.transcribe(samples(pcm), decoderState: &state)
                    response = Response(text: result.text)
                } catch {
                    response = Response(error: "Transcription failed.")
                }
                try send(response)
            }
        } catch {
            diagnostic("Parakeet worker failed: \(error.localizedDescription)")
            exit(1)
        }
    }

    private static func samples(_ pcm: Data) -> [Float] {
        pcm.withUnsafeBytes { bytes in
            (0..<(pcm.count / 2)).map { index in
                let signed = bytes.loadUnaligned(fromByteOffset: index * 2, as: Int16.self)
                return Float(Int16(littleEndian: signed)) / 32_768
            }
        }
    }

    private static func diagnostic(_ message: String) {
        try? FileHandle.standardError.write(contentsOf: Data((message + "\n").utf8))
    }
}
