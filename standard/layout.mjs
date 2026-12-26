// This is the display port of the font. A group carries independent span
// policies for each axis. A run carries its glyph bank, leading and baseline.
// No component names, palette, font sizes or artwork are known here.
const cp = String.fromCharCode
const more = Symbol('more')
const advance = 1, stretch = 2

export function decode(stream, property) {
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
        const base = 0xe000 + 128 * read()
        node.base = base
        node.leading = read()
        node.baseline = read()
        node.letters = [...string()].map(c => cp(base + c.charCodeAt(0)))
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

// An ink handle selects a list of native glyph placements in the same
// font. The extent fields pin each edge to the near or far edge of the
// measured span. Zero advance terminates the list.
export function placeInk(ctx, { ink, parameter, x, y, w, h }) {
  const edge = (v, span) => v < 64 ? v : span - (v - 64)
  for (let i = 0; i < 128; i++) {
    const m = ctx.measureText(cp(0xe500 + i, 0xe600 + parameter, 0xe700 + ink))
    const glyph = Math.round(m.width)
    if (!glyph) return
    const l = edge(Math.round(m.actualBoundingBoxLeft) - 1, w)
    const t = edge(Math.round(m.actualBoundingBoxAscent) - 1, h)
    const r = edge(Math.round(m.actualBoundingBoxRight) - 1, w)
    const b = edge(Math.round(m.actualBoundingBoxDescent) - 1, h)
    if (r <= l || b <= t) continue
    ctx.save()
    ctx.translate(x + l, y + t)
    ctx.scale((r - l) / 64, (b - t) / 64)
    ctx.fillText(cp(0xe000 + glyph), 0, 0)
    ctx.restore()
  }
  throw Error('Unterminated glyph list')
}

function extent(spans, policy, gap) {
  return policy === advance
    ? spans.reduce((x, y) => x + y, 0) + Math.max(0, spans.length - 1) * gap
    : Math.max(0, ...spans)
}

export function layout(ctx, root, { width, scale }) {
  function measure(n) {
    if (n.letters) {
      n.advances = n.letters.map(c => ctx.measureText(c).width)
      n.natural = Math.ceil(n.advances.reduce((x, y) => x + y, 0))
    } else if (n.span !== undefined) n.natural = Math.max(0, n.span)
    else n.natural = 2 * n.pad + extent(n.children.map(measure), n.horizontal, n.gap)
    return n.natural
  }
  function place(n, x, y, w) {
    Object.assign(n, { x, y, w })
    if (n.letters) {
      n.lines = ['']
      let taken = 0
      n.letters.forEach((c, i) => {
        if (taken && taken + n.advances[i] > w) {
          n.lines.push('')
          taken = 0
        }
        n.lines[n.lines.length - 1] += c
        taken += n.advances[i]
      })
      n.h = n.leading * n.lines.length
    } else if (n.span !== undefined) n.h = n.natural
    else {
      let left = x + n.pad, top = y + n.pad, free = w - n.natural
      let flex = n.children.filter(c => c.flex).length
      for (const child of n.children) {
        let cw = child.natural
        if (n.horizontal === stretch) cw = Math.max(0, w - 2 * n.pad)
        if (n.horizontal === advance && child.letters && free < 0) {
          const shrink = Math.min(-free, Math.max(0, cw - Math.ceil(Math.max(0, ...child.advances))))
          cw -= shrink
          free += shrink
        }
        if (n.horizontal === advance && child.flex) {
          cw = Math.max(0, Math.floor(free / flex--))
          free -= cw
        }
        place(child, left, top, cw)
        if (n.horizontal === advance) left += cw + n.gap
        if (n.vertical === advance) top += child.h + n.gap
      }
      n.h = 2 * n.pad + extent(n.children.map(c => c.h), n.vertical, n.gap)
    }
  }
  ctx.font = '64px Standard'
  ctx.textRendering = 'geometricPrecision'
  measure(root)
  place(root, 0, 0, width)
  const height = Math.max(1, root.h)
  ctx.canvas.width = Math.round(width * scale)
  ctx.canvas.height = Math.round(height * scale)
  ctx.scale(scale, scale)
  ctx.font = '64px Standard'
  ctx.textRendering = 'geometricPrecision'
  const targets = []
  function paint(n) {
    const { x, y, w, h, key, label } = n
    if (n.ink) placeInk(ctx, n)
    if (key) targets.push({ x, y, w, h, key, label })
    n.lines?.forEach((line, i) => ctx.fillText(line, x, y + n.baseline + n.leading * i))
    n.children.forEach(paint)
  }
  paint(root)
  return { targets, width, height }
}
