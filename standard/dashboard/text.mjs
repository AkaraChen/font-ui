import { layout, tuples } from './port.mjs'

const cp = String.fromCodePoint
// The operands select a GSUB record. Only the font knows its glyph.
const token = (bank, u, v = 0) => cp(0x100000 + bank, 0xea00 + u, 0xea00 + v)

export function measureText(n) {
  n.codes = Array.from(n.letters, c => c.charCodeAt(0) + 128*n.style)
  const [bank, ...origins] = layout(25, [n.style, n.codes.length, ...n.codes], n.codes.length+2, 1024 + 16*n.codes.length)
  n.measured = origins.pop()
  n.bank = bank
  n.offsets = []
  let base = 0
  for (const x of origins) {
    if (x < 0) base += 512
    else n.offsets.push(base + x/16)
  }
  return n.measured
}

export function typeset(n, line) {
  const { w, measured, leading, baseline, codes } = n
  const measure = (from, width) => layout(6, [w, codes.length - from, width, leading, baseline,
    ...codes.slice(from)], 4, 1024 + 24*codes.length)
  if (!line || measured <= w) {
    const lines = measure(0, measured)
    n.h = lines.at(-1)
    n.lines = tuples(lines.slice(0, -1), 3)
    return
  }
  n.lines = []
  n.h = 0
  let start = 0
  while (start < codes.length) {
    const [fit, space] = measure(start, -1)
    const r = line([start, fit, space, codes.length, n.h, leading, baseline].map(String))
    const box = [+r.column, +r.inset, +r.shift]
    const next = +r.initial
    if (![...box, next, +r.high].every(Number.isSafeInteger) || next <= start ||
        box[0] < start || box[0] >= box[1] || box[1] > next || next > codes.length)
      throw Error('Invalid line record')
    n.lines.push(box)
    n.h = +r.high
    start = next
  }
}

export function compose(density = 1) {
  const scale = Math.round(density * 1024)
  let text = '', recording
  function glyph(x, y, bank, u, v) {
    const g = token(bank, u, v)
    if (recording) recording.push([g, x, y])
    text += encode(g, x, y)
  }
  function encode(g, left, top) {
    let codes = ''
    const x = Math.round((left + 8) * 16),
      y = Math.round((top + 8) * 4)
    if (!(x >= 0 && y >= 0 && x < 8192 * 16 && y < 8192 * 4)) throw Error('Position capacity')
    const block = (x >> 14) + 8 * (y >> 12)
    const fraction = (x & 15) + 16 * (y & 3)
    if (block) codes += cp(0xf800 + block)
    if (fraction) codes += cp(0xf340 + fraction)
    if (x & 0x3e00) codes += cp(0xf440 + ((x >> 9) & 31))
    if (y & 0xf80) codes += cp(0xf640 + ((y >> 7) & 31))
    return codes + cp(0xf400 + ((x >> 4) & 31), 0xf600 + ((y >> 2) & 31)) + g
  }
  // WORD JOINER gives the shaper a zero-width boundary on either side
  // of a replaceData edit. Keep the rest of the long run intact.
  async function record(paint) {
    if (recording) throw Error('Nested sticky regions')
    const glyphs = []
    recording = glyphs
    text += '\u2060'
    const start = text.length
    await paint()
    const length = text.length - start
    text += '\u2060'
    recording = undefined
    return { start, length, at: dy => glyphs.map(([g, x, y]) => encode(g, x, y + dy)).join('') }
  }
  function line(n, x, y) {
    for (const [i,j,dy] of n.lines)
      for (let k=i; k<j; k++)
        glyph(x+n.offsets[k]-n.offsets[i], y+dy, n.bank, n.codes[k] & 127)
  }
  function pieces(port, args, stride) {
    const result = []
    let cursor = 0
    do {
      const row = layout(port, [...args,cursor], 12*stride+1, 1024)
      cursor = row.at(-1)
      result.push(...tuples(row.slice(0,-1), stride))
    } while (cursor)
    return result
  }
  const axis = (span, dim, end) => pieces(10, [span, dim, scale, end < 8184], 2)
  function solid(x, y, w, h, bank, u) {
    if (!w && !h) return glyph(x, y, bank, u)
    const rows = axis(h, 1, y + h)
    for (const [dx, col] of axis(w, 0, x + w))
      for (const [dy, row] of rows) glyph(x+dx, y+dy, bank, col, row)
  }
  function paint(n, x, y, paper, focus) {
    const layers = layout(8, [n.w,n.h,n.parameter,n.shadow,focus,n.outline,n.ink,paper,n.icon ?? -1,n.px], 24)
    for (const [dx,dy,w,h,r,ink] of tuples(layers, 6)) {
      if (!w && !h) glyph(x+dx, y+dy, ink, r)
      else for (const [i,j,...piece] of tuples(layout(9, [w,h,r,ink], 42), 6))
        solid(x+dx+i, y+dy+j, ...piece)
    }
  }
  function path(x, y, points, ink, fill) {
    for (const [dx,dy,h,index] of points) {
      if (fill) for (const [at,key] of axis(h, 2, 0)) glyph(x+dx, y+at, fill, key)
      glyph(x+dx, y+dy/4, ink, index)
    }
  }
  function plane(kind, x, y, w, h, ink) {
    if (kind === -1) return solid(x, y, w, h, ink)
    if (kind !== -2) throw Error('Invalid plane')
    const cols = pieces(12, [w, ...layout(11, [scale], 2, 1024)], 3)
    for (const [dy, shade] of tuples(layout(18, [h], 96, 1024), 2))
      for (const [dx, size, bank] of cols)
        glyph(Math.round((x+dx)*density)/density, y+dy, bank, size, shade)
  }
  function hit(code, x, y, right, bottom) {
    glyph(x, y, 3986, code)
    glyph(right, bottom, 3986, 0)
    return { key:cp(code), x, y, w:right-x, h:bottom-y }
  }
  return { line, hit, path, plane, paint, record, finish: () => text,
    append: part => { text += part }, get recording() { return !!recording } }
}
