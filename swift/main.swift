import Foundation

// Sample policy. Reparse the serialized DSL even on a native click.
func activate(_ id: String, in source: String) throws -> String {
    let form = try Form(source)
    guard let field = form.nodes.first(where: { $0["id"] == id }) else { return source }
    form.root["focus"] = id
    form.root["selection"] = ""
    switch field.name {
    case "check": field["checked"] = field["checked"] == "true" ? "" : "true"
    case "radio":
        for f in form.nodes where f["group"] == field["group"] { f["checked"] = "" }
        field["checked"] = "true"
    case "button":
        for f in form.nodes where f["id"] == "email" {
            f["error"] = f["value"].contains("@") ? "" : "Enter a valid email address"
        }
    default: break
    }
    return form.root.xmlString
}

if CommandLine.arguments.contains("--dump") {
    var dsl = String(decoding: FileHandle.standardInput.readDataToEndOfFile(), as: UTF8.self)
    for id in CommandLine.arguments.dropFirst(2) { dsl = try activate(id, in: dsl) }
    let run = try Form(dsl).compile()
    print(String(decoding: try JSONEncoder().encode(run), as: UTF8.self))
    exit(0)
}

#if canImport(AppKit)
    import AppKit
    import CoreText

    final class FormView: NSTextView {
        var source = ""
        var fields: [Run.Field] = []

        func displayDSL(_ dsl: String) throws {
            let run = try Form(dsl).compile()
            source = dsl
            fields = run.fields
            let descriptor = NSFontDescriptor(name: "PortableUI-Regular", size: 18)
                .addingAttributes([
                    .variation: [0x5041_4458: run.pad],  // PADX
                    .featureSettings: [
                        [kCTFontOpenTypeFeatureTag as String: "calt", kCTFontOpenTypeFeatureValue as String: 1]
                    ],
                ])
            guard let font = NSFont(descriptor: descriptor, size: 18) else { fatalError("Missing Portable UI") }
            textStorage?.setAttributedString(
                NSAttributedString(
                    string: run.text,
                    attributes: [.font: font, .foregroundColor: NSColor(white: 0.12, alpha: 1)]))
        }

        func hit(_ p: NSPoint) -> String? {
            guard let layout = layoutManager, let container = textContainer else { return nil }
            let point = NSPoint(x: p.x - textContainerOrigin.x, y: p.y - textContainerOrigin.y)
            let glyph = layout.glyphIndex(for: point, in: container)
            guard glyph < layout.numberOfGlyphs,
                layout.boundingRect(forGlyphRange: NSRange(location: glyph, length: 1), in: container).contains(
                    point)
            else { return nil }
            let index = layout.characterIndexForGlyph(at: glyph)
            return fields.first { ($0.from..<$0.end).contains(index) }?.id
        }

        override func mouseDown(with event: NSEvent) {
            if let id = hit(convert(event.locationInWindow, from: nil)) {
                do { try displayDSL(activate(id, in: source)) } catch {
                    NSLog("Invalid DSL %@", String(describing: error))
                }
            }
        }
    }

    let app = NSApplication.shared
    app.setActivationPolicy(.regular)
    let url = URL(fileURLWithPath: "web/fonts/PortableUI.ttf")
    guard CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil) else {
        fatalError("Register Portable UI")
    }
    let rect = NSRect(x: 0, y: 0, width: 410, height: 565)
    let window = NSWindow(contentRect: rect, styleMask: [.titled, .closable], backing: .buffered, defer: false)
    let view = FormView(frame: rect)
    view.isEditable = false
    view.isSelectable = false
    view.backgroundColor = .white
    view.textContainerInset = NSSize(width: 32, height: 18)
    window.contentView = view
    window.title = "Portable UI"
    try view.displayDSL(String(contentsOfFile: "web/profile.ui", encoding: .utf8))
    #if VERIFY
        try MainActor.assumeIsolated { try verify(view) }
    #else
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    #endif
#endif
