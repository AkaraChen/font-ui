import { advance, measure } from './port.mjs'

const cp = String.fromCodePoint
const edges = new Map()

// Each solid region is a sum of power-of-two advances along either axis.
// The font supplies corners directly, including their attachment edges.
function split(span, place, max, step = 2) {
  if (!Number.isInteger(span) || span > 8192) throw Error('Invalid tile extent')
  for (let at = 0; at < span; ) {
    const power = Math.min(max, step * Math.floor(Math.log2(span - at) / step))
    place(at, power)
    at += 2 ** power
  }
}

export function compose(scale) {
  // GPU text rasterization can draw oversized colour glyphs after
  // atlas glyphs in the same run. Keep even the page background in
  // small pieces so it never covers later text, icons or chart strokes.
  const power = scale > 3 ? 4 : 6
  let text = ''
  function glyph(g, left, top) {
    const x = Math.round((left + 8) * 16),
      y = Math.round((top + 8) * 4)
    if (!(x >= 0 && y >= 0 && x < 8192 * 16 && y < 8192 * 4)) throw Error('Position capacity')
    const block = (x >> 14) + 8 * (y >> 12)
    const fraction = (x & 15) + 16 * (y & 3)
    if (block) text += cp(0xf800 + block)
    if (fraction) text += cp(0xf340 + fraction)
    if (x & 0x3e00) text += cp(0xf440 + ((x >> 9) & 31))
    if (y & 0xf80) text += cp(0xf640 + ((y >> 7) & 31))
    text += cp(0xf400 + ((x >> 4) & 31), 0xf600 + ((y >> 2) & 31)) + g
  }
  function line(run, x, y) {
    for (const letter of run) {
      glyph(letter, x, y)
      x += advance(letter)
    }
  }
  function solid(base, x, y, w, h) {
    split(w, (dx, j) => split(h, (dy, k) => glyph(cp(base + j * 11 + k), x + dx, y + dy), power), power)
  }
  function surface(ink, radius, x, y, w, h) {
    const selector = cp(0xe580 + radius, 0xe700 + ink)
    if (!edges.has(selector))
      edges.set(selector, measure('\ue800' + selector + '\ue801' + '\ue813'.repeat(256), 74))
    const fields = edges.get(selector)
    const edge = (v, span) => (v < 64 ? v : span - (v - 64))
    for (let i = 0; i < fields.length; i += 8) {
      const l = edge(fields[i], w),
        t = edge(fields[i + 1], h)
      const r = edge(fields[i + 2], w),
        b = edge(fields[i + 3], h)
      if (l >= r || t >= b) continue
      const base = fields[i + 4] * 16384 + fields[i + 5] * 128 + fields[i + 6]
      if (fields[i + 7]) glyph(cp(base), x + l, y + t)
      else solid(base, x + l, y + t, r - l, b - t)
    }
  }
  function bar(g, x, y, h) {
    const base = 0xf6000 + 16 * (g.codePointAt(0) - 0xe900)
    split(h, (dy, k) => glyph(cp(base + k), x, y + dy), power, 1)
  }
  function band(g, x, y, w) {
    const base = 0xf6200 + 16 * (g.codePointAt(0) - 0xe920)
    for (let dx = 0; dx < w; ) {
      const span = w - dx
      if (power >= 6 && span >= 64) {
        glyph(g, x + dx, y)
        dx += 64
      } else if (span >= 16) {
        glyph(cp(base + 4), x + dx, y)
        dx += 16
      } else {
        glyph(cp(base + 1), x + dx, y)
        dx += 2
      }
    }
  }
  function rule(g, x, y, w) {
    solid(0xf4000 + 256 * ((g.codePointAt(0) - 0xe480) / 5), x, y, w, 1)
  }
  return { glyph, line, surface, bar, band, rule, finish: () => text }
}
