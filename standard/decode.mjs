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
    const end = stream.indexOf(12, i)
    if (end < 0) throw more
    const text = cp(...stream.slice(i, end))
    if (/[^ -~]/.test(text)) throw Error('Invalid text mark')
    i = end + 1
    return text
  }
  const fields = ['pad', 'gap', 'parameter', 'ink']
  function box(kind) {
    const node = { children: [], pad: 0, gap: 0, parameter: 0 }
    if (kind === 1) {
      node.horizontal = read()
      node.vertical = read()
      for (let tag = read(); tag !== 5; tag = read()) {
        if (fields[tag-6]) node[fields[tag-6]] = read()
        else if (tag === 10) node.key = cp(read())
        else if (tag === 11) node.label = string()
        else if (tag === 13 || tag === 14) property(node, read(), tag === 13 ? string() : read())
        else node.children.push(box(tag))
      }
    } else if (kind === 3) {
      node.style = read()
      node.leading = read()
      node.baseline = read()
      const text = string()
      if (raw) node.letters = text
      else {
        node.base = 0xe000 + 128 * node.style
        node.letters = Array.from(text, c => cp(node.base + c.charCodeAt(0)))
      }
    } else if (kind === 4) {
      node.span = read() - 1
      node.flex = node.span < 0
    } else throw Error('Invalid layout mark')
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
