import AppKit
import Foundation
// args: json image outprefix  → outprefix_combo.jpg (노랑 = labelImg 상자, 파랑 = 윤곽 다각형을 한 장에)
// label_example_draw.swift(상자 _1box, 윤곽 _2poly 를 따로 그림)를 바탕으로 둘을 한 장에 그림 (글자·꼭짓점 점 없음)
let a = CommandLine.arguments
let j = try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: a[1]))) as! [String: Any]
let shapes = j["shapes"] as! [[String: Any]]
let src = NSImage(contentsOfFile: a[2])!
let rep0 = NSBitmapImageRep(data: src.tiffRepresentation!)!
let W = rep0.pixelsWide, H = rep0.pixelsHigh
func render(_ out: String) {
  let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: W, pixelsHigh: H, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
  NSGraphicsContext.saveGraphicsState()
  let g = NSGraphicsContext(bitmapImageRep: rep)!; NSGraphicsContext.current = g
  let cg = g.cgContext
  cg.draw(rep0.cgImage!, in: CGRect(x: 0, y: 0, width: W, height: H))
  cg.translateBy(x: 0, y: CGFloat(H)); cg.scaleBy(x: 1, y: -1)  // 이미지 좌표(위가 0)
  for s in shapes {
    let pts = (s["points"] as! [[Double]]).map { CGPoint(x: $0[0], y: $0[1]) }
    let xs = pts.map { $0.x }, ys = pts.map { $0.y }
    let r = CGRect(x: xs.min()!, y: ys.min()!, width: xs.max()! - xs.min()!, height: ys.max()! - ys.min()!)
    cg.setStrokeColor(NSColor(calibratedRed: 1, green: 0.78, blue: 0, alpha: 1).cgColor); cg.setLineWidth(5); cg.stroke(r)
    cg.beginPath(); cg.addLines(between: pts); cg.closePath()
    cg.setFillColor(NSColor(calibratedRed: 0.1, green: 0.4, blue: 1, alpha: 0.18).cgColor); cg.fillPath()
    cg.beginPath(); cg.addLines(between: pts); cg.closePath()
    cg.setStrokeColor(NSColor(calibratedRed: 0.1, green: 0.4, blue: 1, alpha: 1).cgColor); cg.setLineWidth(4); cg.strokePath()
  }
  NSGraphicsContext.restoreGraphicsState()
  try! rep.representation(using: .jpeg, properties: [.compressionFactor: 0.92])!.write(to: URL(fileURLWithPath: out))
}
render(a[3] + "_combo.jpg")
