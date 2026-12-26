import AppKit

// Runs with the actual NSTextView in its window. Never draws a field.
@MainActor
func verify(_ view: FormView) throws {
    let layout = view.layoutManager!
    let container = view.textContainer!
    func click(_ id: String) {
        layout.ensureLayout(for: container)
        let field = view.fields.first { $0.id == id }!
        let glyph = layout.glyphIndexForCharacter(at: field.start)
        let box = layout.boundingRect(forGlyphRange: NSRange(location: glyph, length: 1), in: container)
        let point = NSPoint(x: box.midX + view.textContainerOrigin.x, y: box.midY + view.textContainerOrigin.y)
        precondition(view.hit(point) == id)
        let event = NSEvent.mouseEvent(
            with: .leftMouseDown, location: view.convert(point, to: nil),
            modifierFlags: [], timestamp: 0, windowNumber: view.window!.windowNumber,
            context: nil, eventNumber: 1, clickCount: 1, pressure: 1)!
        let initial = view.string
        view.mouseDown(with: event)
        precondition(view.string != initial)
        print("TextKit hit", id, "at", point, "and reflowed", view.string.utf16.count, "UTF-16 units")
    }
    func capture(_ name: String) throws {
        layout.ensureLayout(for: container)
        let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds)!
        view.cacheDisplay(in: view.bounds, to: rep)
        try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: name))
    }
    try capture("initial.png")
    click("news")
    precondition(view.string.contains("┢Send"))
    try capture("toggled.png")
    click("team")
    precondition(view.string.contains("┧Team"))
    click("save")
    precondition(view.string.contains("┇Enter"))
    try capture("invalid.png")
    click("email")
    precondition(view.string.contains("┘┃"))
    try capture("focus.png")
}
