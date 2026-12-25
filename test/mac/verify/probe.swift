// SPDX-License-Identifier: AGPL-3.0-or-later
// What macOS itself makes of a file, as JSON. probe img|ocr|av FILE, or probe pdf FILE DIR (pages rendered into DIR).
import AVFoundation
import Foundation
import ImageIO
import PDFKit
import Vision

func emit(_ o: Any) { print(String(data: try! JSONSerialization.data(withJSONObject: o), encoding: .utf8)!) }
func die(_ s: String) -> Never { emit(["error": s]); exit(0) }

func load(_ path: String) -> (CGImage, String, Int) {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { die("ImageIO cannot read it") }
    return (img, (CGImageSourceGetType(src) as String?) ?? "?", CGImageSourceGetCount(src))
}

let args = CommandLine.arguments
let mode = args[1], path = args[2]
switch mode {
case "img":
    let (img, type, frames) = load(path)
    let w = img.width, h = img.height
    var px = [UInt8](repeating: 255, count: w * h * 4)
    px.withUnsafeMutableBytes { buf in
        let ctx = CGContext(data: buf.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
        ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
    }
    // the box of everything that is not white, then the middle of each of its quarters: top left, top right, bottom left, bottom right
    var x0 = w, y0 = h, x1 = -1, y1 = -1
    for y in 0..<h { for x in 0..<w {
        let i = (y * w + x) * 4
        if px[i] < 235 || px[i + 1] < 235 || px[i + 2] < 235 { x0 = min(x0, x); x1 = max(x1, x); y0 = min(y0, y); y1 = max(y1, y) }
    } }
    var samples: [[Int]] = []
    if x1 >= 0 {
        for (fx, fy) in [(0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)] {
            let x = x0 + Int(Double(x1 - x0) * fx), y = y0 + Int(Double(y1 - y0) * fy)
            let i = (y * w + x) * 4
            samples.append([Int(px[i]), Int(px[i + 1]), Int(px[i + 2])])
        }
    }
    emit(["w": w, "h": h, "type": type, "frames": frames, "boxw": max(0, x1 - x0 + 1), "boxh": max(0, y1 - y0 + 1), "samples": samples])
case "ocr":
    let (img, _, _) = load(path)
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = true
    do { try VNImageRequestHandler(cgImage: img, options: [:]).perform([req]) } catch { die("Vision: \(error)") }
    emit(["text": (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")])
case "pdf":
    guard let doc = PDFDocument(url: URL(fileURLWithPath: path)) else { die("PDFKit cannot open it") }
    var texts: [String] = [], images: [String] = []
    for n in 0..<doc.pageCount {
        let page = doc.page(at: n)!
        texts.append(page.string ?? "")
        let box = page.bounds(for: .mediaBox)
        let size = NSSize(width: box.width * 2, height: box.height * 2)
        let thumb = page.thumbnail(of: size, for: .mediaBox)
        let out = "\(args[3])/page\(n + 1).png"
        if let t = thumb.tiffRepresentation, let rep = NSBitmapImageRep(data: t), let png = rep.representation(using: .png, properties: [:]) {
            try! png.write(to: URL(fileURLWithPath: out)); images.append(out)
        }
    }
    emit(["pages": texts, "images": images])
case "av":
    let asset = AVURLAsset(url: URL(fileURLWithPath: path))
    emit(["playable": asset.isPlayable, "duration": asset.duration.seconds.isFinite ? asset.duration.seconds : -1])
default:
    die("unknown mode")
}
