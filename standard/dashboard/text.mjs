import { advance, layout, tuples } from './port.mjs'

const cp = String.fromCodePoint
const address = (page, index) => cp(page * 256 + index)

export function compose(density = 1) {
  const scale = Math.round(density * 1024)
  let text = '', recording
  function glyph(g, left, top) {
    if (recording) recording.push([g, left, top])
    text += encode(g, left, top)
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
  function record(paint) {
    if (recording) throw Error('Nested sticky regions')
    const glyphs = []
    recording = glyphs
    text += '\u2060'
    const start = text.length
    paint()
    const length = text.length - start
    text += '\u2060'
    recording = undefined
    return { start, length, at: dy => glyphs.map(([g, x, y]) => encode(g, x, y + dy)).join('') }
  }
  function line(run, x, y) {
    for (const letter of run) {
      glyph(letter, x, y)
      x += advance(letter)
    }
  }
  // The face returns two address displacements and a repeat vector per
  // axis. The host only relocates these records at their parent origin.
  function axis(span, dimension, end) {
    return tuples(layout(10, [span, dimension, scale, end < 8184], 20, 1024), 5)
      .flatMap(([at, page, slot, count, step]) =>
        Array.from({length:count}, (_,i) => [at + i * step, page, slot]))
  }
  function solid(x, y, w, h, page, slot) {
    if (!w && !h) return glyph(address(page, slot), x, y)
    const rows = axis(h, 1, y + h)
    for (const [dx, p, a] of axis(w, 0, x + w))
      for (const [dy, q, b] of rows)
        glyph(address(page + p + q, slot + a + b), x + dx, y + dy)
  }
  function paint(n, x, y, paper, focus) {
    if (!(n.ink || n.shadow || n.outline || focus || n.icon !== undefined)) return
    const layers = layout(8, [n.w,n.h,n.parameter,n.shadow,focus,n.outline,n.ink,paper,n.icon ?? -1,n.px], 24)
    for (const [dx,dy,w,h,r,ink] of tuples(layers, 6)) {
      if (!w && !h) glyph(address(ink,r), x+dx, y+dy)
      else for (const [i,j,...piece] of tuples(layout(9, [w,h,r,ink], 42), 6))
        solid(x+dx+i, y+dy+j, ...piece)
    }
  }
  function bar(x, y, h, page, slot) {
    for (const [dy,p,b] of axis(h, 2, y))
      glyph(address(page+p, slot+b), x, y+dy)
  }
  function wash(x, y, w, h) {
    const pieces = tuples(layout(12, [w, ...layout(11, [scale], 2, 4096)], 12), 6)
    for (const [dy, shade] of tuples(layout(18, [h], 96, 4096), 2))
      for (const [dx, page, slot, stride, count, step] of pieces)
        for (let i=0; i<count; i++)
          glyph(address(page, slot + stride*shade), Math.round((x+dx+i*step)*density)/density, y+dy)
  }
  // Zero-ink delimiters expose the same rectangle to ordinary shapers.
  function hit(code, x, y, right, bottom) {
    glyph(cp(0xf9200 + code), x, y)
    glyph(cp(0xf9200), right, bottom)
    return { key:cp(code), x, y, w:right-x, h:bottom-y }
  }
  return { glyph, line, hit, solid, bar, wash, paint, record, finish: () => text }
}
