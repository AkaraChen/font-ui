import { advance, layout, tuples } from './port.mjs'

const cp = String.fromCodePoint
// These are operands, not cmap addresses of display glyphs. The same
// substitution serves measurement, movable groups and the final string.
const token = (bank, u, v = 0) => cp(0x100000 + bank, 0xea00 + u, 0xea00 + v)

export function measureText(n) {
  const [bank] = layout(25, [n.style, 0], 1)
  const run = n.letters.map(c => token(bank, c.charCodeAt(0)))
  n.measured = Math.ceil(advance(run.join('')))
  n.widths = run.map(g => {
    const units = Math.round(16 * advance(g))
    return [units >> 4, units & 15]
  })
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
    for (const [i,j,dy] of n.lines) {
      const [bank, ...origins] = layout(25, [n.style, j-i, ...n.widths.slice(i,j).flat()], 1+2*(j-i), 1024)
      for (const [k,[dx,frac]] of tuples(origins,2).entries())
        glyph(x+dx+frac/16, y+dy, bank, n.letters[i+k].charCodeAt(0))
    }
  }
  function axis(span, dimension, end) {
    return tuples(layout(10, [span, dimension, scale, end < 8184], 20), 4)
      .flatMap(([at, key, count, step]) => Array.from({length:count}, (_,i) => [at+i*step, key]))
  }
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
  function bar(x, y, h, bank) {
    for (const [dy,key] of axis(h, 2, y)) glyph(x, y+dy, bank, key)
  }
  function wash(x, y, w, h) {
    const pieces = tuples(layout(12, [w, ...layout(11, [scale], 2, 1024)], 10), 5)
    for (const [dy, shade] of tuples(layout(18, [h], 96, 1024), 2))
      for (const [dx, bank, size, count, step] of pieces)
        for (let i=0; i<count; i++)
          glyph(Math.round((x+dx+i*step)*density)/density, y+dy, bank, size, shade)
  }
  function hit(code, x, y, right, bottom) {
    glyph(x, y, 3986, code)
    glyph(right, bottom, 3986, 0)
    return { key:cp(code), x, y, w:right-x, h:bottom-y }
  }
  return { glyph, line, hit, solid, bar, wash, paint, record, finish: () => text }
}
