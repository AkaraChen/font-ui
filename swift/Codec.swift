import Foundation

#if canImport(FoundationXML)
    import FoundationXML
#endif

extension XMLElement {
    subscript(key: String) -> String {
        get { attribute(forName: key)?.stringValue ?? "" }
        set {
            removeAttribute(forName: key)
            if !newValue.isEmpty {
                addAttribute(XMLNode.attribute(withName: key, stringValue: newValue) as! XMLNode)
            }
        }
    }
}

// Pure Foundation. UTF-16 indices match TextKit and browser Range.
struct Run: Encodable {
    struct Field: Encodable {
        let id: String
        let from, start, end: Int
    }
    var text = ""
    var fields: [Field] = []
    let pad: Int
}

private func token(_ n: Int) -> String { String(UnicodeScalar(n)!) }

private func letter(_ c: Unicode.Scalar) -> String {
    switch c.value {
    case 32: return "─"
    case 33...126, 161...172, 174...255, 0x20ac, 0x2019, 0x2014: return String(c)
    default: return "?"
    }
}

struct Form {
    enum Invalid: Error { case markup }
    let root: XMLElement
    let nodes: [XMLElement]

    init(_ source: String) throws {
        guard !source.contains("<!") else { throw Invalid.markup }
        let doc = try XMLDocument(xmlString: source, options: [.nodeLoadExternalEntitiesNever])
        guard let form = doc.rootElement(), form.name == "form",
            (form.stringValue ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        else { throw Invalid.markup }
        root = form
        nodes = (form.children ?? []).compactMap { $0 as? XMLElement }
        var ids = Set<String>()
        for f in nodes {
            guard ["input", "radio", "check", "button"].contains(f.name ?? ""),
                !f["id"].isEmpty, ids.insert(f["id"]).inserted, !f["label"].isEmpty,
                f.name != "radio" || !f["group"].isEmpty, f.childCount == 0
            else { throw Invalid.markup }
        }
    }

    private func entry(_ f: XMLElement, _ focused: Bool) -> String {
        let error = !f["error"].isEmpty
        let hint = !focused && f["value"].isEmpty && !error && !f["hint"].isEmpty
        let state = error ? (focused ? 4 : 3) : focused ? 2 : hint ? 1 : 0
        let cap = 0x2510 + state * 2
        let cols = min(96, max(2, Int(f["cols"]) ?? Int(root["cols"]) ?? 24))
        let selection = root["selection"].split(separator: ":").compactMap { Int($0) }
        let a = selection.first ?? 0
        let b = selection.last ?? 0
        let chars = Array(f[hint ? "hint" : "value"].unicodeScalars)
        let widths = chars.map { (0x4e00...0x9fff).contains($0.value) ? 2 : 1 }
        var offsets = [0]
        for c in chars { offsets.append(offsets.last! + String(c).utf16.count) }
        var start = 0
        var used = 0
        if focused {
            for i in chars.indices where offsets[i] < b {
                used += widths[i]
                while used > cols {
                    used -= widths[start]
                    start += 1
                }
            }
        }
        var result = token(cap)
        var left = cols
        for i in start...chars.count {
            if focused && offsets[i] == a && a == b { result += "┃" }
            guard i < chars.count, widths[i] <= left else { break }
            let wide = widths[i] == 2
            if focused && offsets[i] >= a && offsets[i] < b { result += wide ? "┅" : "┄" }
            result +=
                wide ? token(0x2530 + 2 * state) + String(chars[i]) + token(0x180 + state) : letter(chars[i])
            left -= widths[i]
        }
        return result + String(repeating: "━", count: left) + token(cap + 1)
    }

    func compile() -> Run {
        var run = Run(pad: min(100, max(0, Int(root["pad"]) ?? 0)))
        var lastGroup = ""
        for f in nodes {
            let group = f.name == "radio" ? f["group"] : ""
            if !run.text.isEmpty { run.text += !group.isEmpty && group == lastGroup ? "│" : "\n" }
            lastGroup = group
            let from = run.text.utf16.count
            let label = f["label"].unicodeScalars.map(letter).joined()
            if f.name == "input" { run.text += "┆" + label + "\n" }
            let start = run.text.utf16.count
            let focus = root["focus"] == f["id"]
            switch f.name {
            case "input": run.text += entry(f, focus)
            case "button": run.text += focus ? "├" + label + "┝" : "┚" + label + "┛"
            default:
                let base = group.isEmpty ? 0x2520 : 0x2524
                run.text += token(base + (focus ? 2 : 0) + (f["checked"] == "true" ? 1 : 0)) + label
            }
            run.fields.append(.init(id: f["id"], from: from, start: start, end: run.text.utf16.count))
            if !f["error"].isEmpty { run.text += "\n┇" + f["error"].unicodeScalars.map(letter).joined() }
        }
        return run
    }
}
