// Standalone macOS VideoToolbox 16-bit half-float optical-flow frame interpolator for reframe360.
// Built automatically on macOS with `swiftc -O -parse-as-library`.
//
// Binary stdin/stdout protocol (little-endian):
//   Header (9 bytes): width(u32), height(u32), mode(u8: 0 = random, 1 = sequential)
//   Per request until EOF:
//     phase(f32 in 0..1), frameA(width*height*3 u16 LE rgb48), frameB(width*height*3 u16 LE rgb48)
//   Response per request:
//     frameOut(width*height*3 u16 LE rgb48)

import Foundation
import VideoToolbox
import CoreVideo

func readExact(_ fd: Int32, _ buf: UnsafeMutableRawPointer, _ count: Int) -> Bool {
    var offset = 0
    while offset < count {
        let n = Darwin.read(fd, buf.advanced(by: offset), count - offset)
        if n <= 0 { return false }
        offset += n
    }
    return true
}

func writeExact(_ fd: Int32, _ buf: UnsafeRawPointer, _ count: Int) -> Bool {
    var offset = 0
    while offset < count {
        let n = Darwin.write(fd, buf.advanced(by: offset), count - offset)
        if n <= 0 { return false }
        offset += n
    }
    return true
}

func fillPixelBuffer(_ pb: CVPixelBuffer, from rgb48: UnsafePointer<UInt16>, width: Int, height: Int) {
    CVPixelBufferLockBaseAddress(pb, [])
    defer { CVPixelBufferUnlockBaseAddress(pb, []) }
    let base = CVPixelBufferGetBaseAddress(pb)!
    let stride = CVPixelBufferGetBytesPerRow(pb) / MemoryLayout<Float16>.stride
    let dst = base.assumingMemoryBound(to: Float16.self)
    let inv: Float = 1.0 / 65535.0
    for y in 0..<height {
        let srcRow = rgb48.advanced(by: y * width * 3)
        let dstRow = dst.advanced(by: y * stride)
        for x in 0..<width {
            let si = x * 3
            let di = x * 4
            dstRow[di]     = Float16(Float(srcRow[si])     * inv)
            dstRow[di + 1] = Float16(Float(srcRow[si + 1]) * inv)
            dstRow[di + 2] = Float16(Float(srcRow[si + 2]) * inv)
            dstRow[di + 3] = Float16(1.0)
        }
    }
}

func readPixelBuffer(_ pb: CVPixelBuffer, to rgb48: UnsafeMutablePointer<UInt16>, width: Int, height: Int) {
    CVPixelBufferLockBaseAddress(pb, .readOnly)
    defer { CVPixelBufferUnlockBaseAddress(pb, .readOnly) }
    let base = CVPixelBufferGetBaseAddress(pb)!
    let stride = CVPixelBufferGetBytesPerRow(pb) / MemoryLayout<Float16>.stride
    let src = base.assumingMemoryBound(to: Float16.self)
    for y in 0..<height {
        let srcRow = src.advanced(by: y * stride)
        let dstRow = rgb48.advanced(by: y * width * 3)
        for x in 0..<width {
            let si = x * 4
            let di = x * 3
            dstRow[di]     = UInt16(max(0.0, min(1.0, Float(srcRow[si])))     * 65535.0 + 0.5)
            dstRow[di + 1] = UInt16(max(0.0, min(1.0, Float(srcRow[si + 1]))) * 65535.0 + 0.5)
            dstRow[di + 2] = UInt16(max(0.0, min(1.0, Float(srcRow[si + 2]))) * 65535.0 + 0.5)
        }
    }
}

/// Allocates a fresh IOSurface-backed 16-bit half-float RGBA buffer (avoids CVPixelBufferPool GPU reuse hazards).
func makeBuffer(width: Int, height: Int, attrs: [String: any Sendable]) -> CVPixelBuffer {
    var pb: CVPixelBuffer?
    let status = CVPixelBufferCreate(nil, width, height, kCVPixelFormatType_64RGBAHalf, attrs as CFDictionary, &pb)
    precondition(status == kCVReturnSuccess && pb != nil)
    return pb!
}

@main struct Reframe360Vfi {
    static func main() async throws {
        var header = [UInt8](repeating: 0, count: 9)
        guard readExact(STDIN_FILENO, &header, 9) else { exit(0) }
        let width = Int(header.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 0, as: UInt32.self).littleEndian })
        let height = Int(header.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 4, as: UInt32.self).littleEndian })
        let subMode: VTFrameRateConversionParameters.SubmissionMode = (header[8] == 1) ? .sequential : .random

        guard width >= 16, height >= 16,
              VTFrameRateConversionConfiguration.isSupported,
              let cfg = VTFrameRateConversionConfiguration(
                frameWidth: width,
                frameHeight: height,
                usePrecomputedFlow: false,
                qualityPrioritization: .quality,
                revision: .revision1
              ) else {
            fputs("reframe360-vfi: VTFrameRateConversionConfiguration is not supported on this Mac or dimensions \(width)x\(height)\n", stderr)
            exit(2)
        }
        let processor = VTFrameProcessor()
        try processor.startSession(configuration: cfg)

        let frameSamples = width * height * 3
        let frameBytes = frameSamples * 2
        var bufA = [UInt16](repeating: 0, count: frameSamples)
        var bufB = [UInt16](repeating: 0, count: frameSamples)
        var bufOut = [UInt16](repeating: 0, count: frameSamples)
        var phaseRaw: UInt32 = 0
        var idx: Int64 = 0

        while readExact(STDIN_FILENO, &phaseRaw, 4) {
            let phase = max(0.001, min(0.999, Float(bitPattern: phaseRaw.littleEndian)))
            guard readExact(STDIN_FILENO, &bufA, frameBytes),
                  readExact(STDIN_FILENO, &bufB, frameBytes) else { break }

            let pbA = makeBuffer(width: width, height: height, attrs: cfg.sourcePixelBufferAttributes)
            let pbB = makeBuffer(width: width, height: height, attrs: cfg.sourcePixelBufferAttributes)
            let pbOut = makeBuffer(width: width, height: height, attrs: cfg.destinationPixelBufferAttributes)

            fillPixelBuffer(pbA, from: bufA, width: width, height: height)
            fillPixelBuffer(pbB, from: bufB, width: width, height: height)

            let t0 = CMTime(value: idx * 2000, timescale: 25000)
            let t1 = CMTime(value: idx * 2000 + 1000, timescale: 25000)
            let td = CMTime(value: idx * 2000 + Int64((phase * 1000.0).rounded()), timescale: 25000)
            let params = VTFrameRateConversionParameters(
                sourceFrame: VTFrameProcessorFrame(buffer: pbA, presentationTimeStamp: t0)!,
                nextFrame: VTFrameProcessorFrame(buffer: pbB, presentationTimeStamp: t1)!,
                opticalFlow: nil,
                interpolationPhase: [phase],
                submissionMode: subMode,
                destinationFrames: [VTFrameProcessorFrame(buffer: pbOut, presentationTimeStamp: td)!]
            )!
            _ = try await processor.process(parameters: params)
            readPixelBuffer(pbOut, to: &bufOut, width: width, height: height)
            guard writeExact(STDOUT_FILENO, &bufOut, frameBytes) else { break }
            idx += 1
        }
        processor.endSession()
    }
}
