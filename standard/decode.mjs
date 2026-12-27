// This is the display port of the font. A group carries independent span
// policies for each axis. A run carries its glyph bank, leading and baseline.
// No component names, palette, font sizes or artwork are known here.
const cp = String.fromCharCode
const more = Symbol('more')

export function decode(stream, property, raw = false) {
  let i = 0
  function read() {
    if (i === stream.length) throw more
    return stream[i++]
  }
  function string() {
    let text = ''
    for (let c = read(); c !== 12; c = read()) {
      if (c < 32 || c > 126) throw Error('Invalid text mark')
      text += cp(c)
    }
    return text
  }
  function box(kind) {
    const node = { children: [], pad: 0, gap: 0, parameter: 0 }
    switch (kind) {
      case 1:
        node.horizontal = read()
        node.vertical = read()
        for (let tag = read(); tag !== 5; tag = read()) {
          switch (tag) {
            case 6: node.pad = read(); break
            case 7: node.gap = read(); break
            case 8: node.parameter = read(); break
            case 9: node.ink = read(); break
            case 10: node.key = cp(read()); break
            case 11: node.label = string(); break
            case 13: case 14: property(node, read(), tag === 13 ? string() : read()); break
            default: node.children.push(box(tag))
          }
        }
        break
      case 3: {
        node.style = read()
        node.leading = read()
        node.baseline = read()
        node.letters = [...string()]
        if (!raw) {
          node.base = 0xe000 + 128 * node.style
          node.letters = node.letters.map(c => cp(node.base + c.charCodeAt(0)))
        }
        break
      }
      case 4:
        node.span = read() - 1
        node.flex = node.span < 0
        break
      default: throw Error('Invalid layout mark')
    }
    return node
  }
  try {
    const root = box(read())
    if (read() !== 0) throw Error('Missing end of frame')
    return root
  } catch (e) {
    if (e !== more) throw e
  }
}
