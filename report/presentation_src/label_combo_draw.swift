import AppKit
import Foundation
// args: json image outprefix
let a = CommandLine.arguments
let j = try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: a[1]))) as! [String: Any]
let shapes = j["shapes"] as! [[String: Any]]
let src = NSImage(contentsOfFile: a[2])!
let rep0 = NSBitmapImageRep(data: src.tiffRepresentation!)!
let W = rep0.pixelsWide, H = rep0.pixelsHigh
func render(_ mode: Int, _ out: String) {
  let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: W, pixelsHigh: H, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
  NSGraphicsContext.saveGraphicsState()
  let g = NSGraphicsContext(bitmapImageRep: rep)!; NSGraphicsContext.current = g
  let cg = g.cgContext
  cg.draw(rep0.cgImage!, in: CGRect(x: 0, y: 0, width: W, height: H))
  cg.translateBy(x: 0, y: CGFloat(H)); cg.scaleBy(x: 1, y: -1)  // 이미지 좌표(위가 0)
  for s in shapes {
    let pts = (s["points"] as! [[Double]]).map { CGPoint(x: $0[0], y: $0[1]) }
    let label = s["label"] as! String
    if mode == 3 {
      let xs = pts.map { $0.x }, ys = pts.map { $0.y }
      let r = CGRect(x: xs.min()!, y: ys.min()!, width: xs.max()! - xs.min()!, height: ys.max()! - ys.min()!)
      cg.setStrokeColor(NSColor(calibratedRed: 1, green: 0.78, blue: 0, alpha: 1).cgColor); cg.setLineWidth(5); cg.stroke(r)
      cg.beginPath(); cg.addLines(between: pts); cg.closePath()
      cg.setFillColor(NSColor(calibratedRed: 0.1, green: 0.4, blue: 1, alpha: 0.18).cgColor); cg.fillPath()
      cg.beginPath(); cg.addLines(between: pts); cg.closePath()
      cg.setStrokeColor(NSColor(calibratedRed: 0.1, green: 0.4, blue: 1, alpha: 1).cgColor); cg.setLineWidth(4); cg.strokePath()
      continue
    }
    if mode == 1 {
      let xs = pts.map { $0.x }, ys = pts.map { $0.y }
      let r = CGRect(x: xs.min()!, y: ys.min()!, width: xs.max()! - xs.min()!, height: ys.max()! - ys.min()!)
      cg.setStrokeColor(NSColor(calibratedRed: 1, green: 0.78, blue: 0, alpha: 1).cgColor); cg.setLineWidth(5); cg.stroke(r)
      cg.setFillColor(NSColor(calibratedRed: 1, green: 0.78, blue: 0, alpha: 1).cgColor)
      let ty = max(r.minY - 30, 0)
      cg.fill(CGRect(x: r.minX - 2.5, y: ty, width: CGFloat(label.count) * 14 + 16, height: 30))
      NSGraphicsContext.saveGraphicsState()
      cg.saveGState(); cg.translateBy(x: r.minX + 6, y: ty + 25); cg.scaleBy(x: 1, y: -1)
      (label as NSString).draw(at: .zero, withAttributes: [.font: NSFont.boldSystemFont(ofSize: 22), .foregroundColor: NSColor.black])
      cg.restoreGState(); NSGraphicsContext.restoreGraphicsState()
    } else {
      cg.beginPath(); cg.addLines(between: pts); cg.closePath()
      cg.setFillColor(NSColor(calibratedRed: 0, green: 0.8, blue: 0.47, alpha: 0.35).cgColor); cg.fillPath()
      cg.beginPath(); cg.addLines(between: pts); cg.closePath()
      cg.setStrokeColor(NSColor(calibratedRed: 0, green: 0.9, blue: 0.47, alpha: 1).cgColor); cg.setLineWidth(4); cg.strokePath()
      cg.setFillColor(NSColor.white.cgColor)
      let step = max(1, pts.count / 40)
      for (i, p) in pts.enumerated() where i % step == 0 { cg.fillEllipse(in: CGRect(x: p.x - 3.5, y: p.y - 3.5, width: 7, height: 7)) }
    }
  }
  NSGraphicsContext.restoreGraphicsState()
  try! rep.representation(using: .jpeg, properties: [.compressionFactor: 0.92])!.write(to: URL(fileURLWithPath: out))
}
render(3, a[3] + "_combo.jpg")
