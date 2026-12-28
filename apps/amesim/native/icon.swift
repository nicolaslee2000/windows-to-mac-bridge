import AppKit

func col(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> NSColor {
    NSColor(srgbRed: r, green: g, blue: b, alpha: a)
}

func grad(_ stops: [(NSColor, CGFloat)]) -> NSGradient {
    NSGradient(colors: stops.map { $0.0 }, atLocations: stops.map { $0.1 }, colorSpace: .sRGB)!
}

func withShadow(_ s: CGFloat, dy: CGFloat, blur: CGFloat, _ color: NSColor, _ body: () -> Void) {
    NSGraphicsContext.saveGraphicsState()
    let sh = NSShadow()
    sh.shadowOffset = NSSize(width: 0, height: dy * s)
    sh.shadowBlurRadius = blur * s
    sh.shadowColor = color
    sh.set()
    body()
    NSGraphicsContext.restoreGraphicsState()
}

func clipped(_ path: NSBezierPath, _ body: () -> Void) {
    NSGraphicsContext.saveGraphicsState()
    path.addClip()
    body()
    NSGraphicsContext.restoreGraphicsState()
}

/// Draws on a 1024-unit canvas; `s` is the pixel scale (for shadow metrics).
func drawIcon(_ s: CGFloat) {
    // Enamel body with transparent macOS-style margins
    let body = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185)
    withShadow(s, dy: -14, blur: 28, col(0, 0.1, 0.12, 0.45)) { col(0, 0.3, 0.35).setFill(); body.fill() }
    grad([(col(0.36, 0.88, 0.86), 0), (col(0.03, 0.56, 0.62), 0.5), (col(0, 0.25, 0.31), 1)]).draw(in: body, angle: -90)
    clipped(body) {
        grad([(col(1, 1, 1, 0.34), 0), (col(1, 1, 1, 0), 1)])
            .draw(in: NSBezierPath(ovalIn: NSRect(x: -60, y: 540, width: 1144, height: 480)), angle: -90)
        grad([(col(0.4, 1, 0.85, 0.3), 0), (col(0.4, 1, 0.85, 0), 1)])
            .draw(fromCenter: NSPoint(x: 512, y: 130), radius: 0, toCenter: NSPoint(x: 512, y: 130), radius: 520, options: [])
        col(1, 1, 1, 0.22).setStroke()
        body.lineWidth = 6
        body.stroke()
    }

    // Thick white spring (drawn first; mass ends cover its tips)
    let spring = NSBezierPath()
    spring.lineCapStyle = .round
    spring.lineJoinStyle = .round
    spring.move(to: NSPoint(x: 300, y: 512))
    spring.line(to: NSPoint(x: 356, y: 512))
    let n = 5
    for k in 0..<n {
        let x = 356 + 312 * (CGFloat(k) + 0.5) / CGFloat(n)
        spring.line(to: NSPoint(x: x, y: 512 + (k % 2 == 0 ? 105 : -105)))
    }
    spring.line(to: NSPoint(x: 668, y: 512))
    spring.line(to: NSPoint(x: 724, y: 512))
    withShadow(s, dy: -10, blur: 22, col(0, 0.12, 0.16, 0.5)) {
        col(0.78, 0.96, 0.95).setStroke()
        spring.lineWidth = 48
        spring.stroke()
    }
    col(1, 1, 1).setStroke()
    spring.lineWidth = 32
    spring.stroke()

    // Two luminous masses
    for x: CGFloat in [190, 704] {
        let m = NSBezierPath(roundedRect: NSRect(x: x, y: 372, width: 130, height: 280), xRadius: 38, yRadius: 38)
        withShadow(s, dy: 0, blur: 60, col(0.45, 1, 0.85, 0.7)) { col(0.8, 1, 0.97).setFill(); m.fill() }
        grad([(col(0.97, 1, 1), 0), (col(0.55, 0.93, 0.93), 0.6), (col(0.25, 0.75, 0.78), 1)]).draw(in: m, angle: -90)
        clipped(m) {
            col(1, 1, 1, 0.65).setFill()
            NSBezierPath(roundedRect: NSRect(x: x + 16, y: 532, width: 34, height: 100), xRadius: 17, yRadius: 17).fill()
            col(0, 0.35, 0.4, 0.25).setStroke()
            m.lineWidth = 8
            m.stroke()
        }
    }

    // Tiny mint accent
    let dot = NSBezierPath(ovalIn: NSRect(x: 749, y: 492, width: 40, height: 40))
    withShadow(s, dy: 0, blur: 16, col(0.3, 1, 0.7, 0.9)) { col(0.35, 1, 0.72).setFill(); dot.fill() }
    col(0, 0.4, 0.42, 0.5).setStroke()
    dot.lineWidth = 5
    dot.stroke()
}

func png(_ px: Int) -> Data? {
    guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8,
                                     samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                     colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0),
          let ctx = NSGraphicsContext(bitmapImageRep: rep) else { return nil }
    let s = CGFloat(px) / 1024
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = ctx
    ctx.cgContext.scaleBy(x: s, y: s)
    drawIcon(s)
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])
}

let sets: [(Int, String)] = [
    (16, "16x16"), (32, "16x16@2x"), (32, "32x32"), (64, "32x32@2x"),
    (128, "128x128"), (256, "128x128@2x"), (256, "256x256"), (512, "256x256@2x"),
    (512, "512x512"), (1024, "512x512@2x"),
]

guard CommandLine.arguments.count == 2 else {
    FileHandle.standardError.write(Data("usage: icon <iconset-dir>\n".utf8))
    exit(64)
}
let dir = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
do {
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    for (px, name) in sets {
        guard let data = png(px) else { throw CocoaError(.fileWriteUnknown) }
        try data.write(to: dir.appending(path: "icon_\(name).png", directoryHint: .notDirectory))
    }
} catch {
    FileHandle.standardError.write(Data("icon rendering failed: \(error)\n".utf8))
    exit(1)
}
