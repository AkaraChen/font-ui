import { advance, measure } from './port.mjs'

const cp = String.fromCodePoint
const edges = new Map()

// A pair of independently rasterized edges can leave a partly covered
// pixel. Lap only opaque pieces, stopping exactly at the outside edge.
function split(span, place, max, anchored = false) {
  if (!Number.isInteger(span) || span > 8192) throw Error('Invalid tile extent')
  for (let at = 0; at < span; ) {
    const remaining = span - at
    // Even an exact power of two needs a near and a far origin if it
    // borders independently positioned corners. Each lap needs 2+ units.
    const limit = anchored && !at && span > 2 ? span - 1 : remaining
    const power = Math.min(max, Math.floor(Math.log2(limit)))
    const far = anchored && at > 0 && 2 ** power === remaining
    place(far ? span : at, power, far)
    at += 2 ** power
    if (at < span) at--
  }
}

export function compose(density = 1) {
  // GPU text rasterization can draw oversized colour glyphs after
  // atlas glyphs in the same run. Keep even the page background in
  // small pieces so it never covers later text, icons or chart strokes.
  const power = density > 3 ? 4 : 6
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
  function solid(base, x, y, w, h) {
    split(w, (dx, j, right) => {
      split(h, (dy, k, bottom) => {
        const anchor = (right ? 1 : 0) + (bottom ? 2 : 0)
        glyph(cp(base + 0x3000 * anchor + j * 11 + k), x + dx, y + dy)
      }, power, y + h < 8184)
    }, power, x + w < 8184)
  }
  function surface(ink, radius, x, y, w, h) {
    radius = Math.min(radius, Math.floor(Math.min(w, h) / 2))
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
      const corner = fields[i + 7]
      if (corner) glyph(cp(base), x + (corner & 2 ? r : l), y + (corner & 4 ? b : t))
      else solid(base, x + l, y + t, r - l, b - t)
    }
  }
  function bar(g, x, y, h) {
    const base = 0xf6000 + 16 * (g.codePointAt(0) - 0xe900)
    split(h, (dy, k) => glyph(cp(base + k), x, y + dy), power)
  }
  // Lapping a translucent wash would change the colour. At each join
  // pick a width that reaches the next snapped origin with minimal error.
  // Leave the last edge free, so the band still fits the requested span.
  function band(g, x, y, w) {
    const base = 0xfe000 + 64 * (g.codePointAt(0) - 0xe920)
    const limit = 2 ** power
    while (w > 0) {
      const left = Math.round(x * density)
      let width = w
      if (w > limit) {
        let best = Infinity
        for (let k = limit; k >= limit / 4; k--) {
          const error = Math.abs(Math.round((x + k) * density) - left - k * density)
          if (error < best) {
            best = error
            width = k
          }
          if (!best) break
        }
      }
      glyph(width === 64 ? g : cp(base + width), left / density, y)
      x += width
      w -= width
    }
  }
  function rule(g, x, y, w) {
    solid(0xf4000 + 256 * ((g.codePointAt(0) - 0xe480) / 5), x, y, w, 1)
  }
  return { glyph, line, surface, bar, band, rule, record, finish: () => text }
}
