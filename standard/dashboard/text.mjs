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

export async function typeset(n, line, pause) {
  const { w, measured, leading, baseline, codes } = n
  const measure = (from, width) => layout(6, [w, codes.length - from, width, leading, baseline,
    ...codes.slice(from)], 4, 1024 + 24*codes.length)
  if (!line) {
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
    await pause()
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

// Some engines shape source one word at a time and paint a horizontal
// run on a single baseline. Use native preformatted lines there. Each
// quarter pixel is a line, and each return upwards starts another column.
// Subtract the one-pixel column step from the horizontal advance.
// With symmetric metrics the baseline is at the line centre. Leave room
// on either side for corners and outlines anchored outside their box.
let lines = false
// A nonempty line reserves a 64px font box across column breaks.
// Keep half the box plus 16px of outline overscan on both sides.
export const gutter = 48
export function useLines(face) {
  face.ascentOverride = face.descentOverride = '50%'
  lines = true
}

export function printLines(parts, height) {
  const step = 4 * (height + 2 * gutter)
  // Some ports also drop horizontal GPOS offsets while painting.
  // Position with blank hmtx magnitudes and leave only the subpixel
  // correction to GPOS. Keep the original paint order on backtracking.
  let column = 0, last = -1, prev = 0, indent = 0
  const runs = []
  for (const [g,x,y] of parts) {
    const row = Math.round((y + gutter) * 4)
    if (row < 0 || row >= step) throw Error('Line capacity')
    const left = Math.round(x)
    const wrap = row < last || (row === last && left < prev)
    if (wrap) column++
    const start = wrap || row !== last
    const skip = wrap ? step - last + row : row - Math.max(0,last)
    const dx = left - (start ? column : prev)
    if (start) indent = Math.max(indent, -dx)
    runs.push([skip, start, dx, encode(g, x - left, 50)])
    last = row
    prev = left
  }
  let text = ''
  for (const [skip, start, dx, glyph] of runs) {
    let move = dx + (start ? indent : 0)
    text += '\n'.repeat(skip)
    while (move > 0) {
      const by = Math.min(move, 1023)
      text += cp(0xea00 + by)
      move -= by
    }
    text += glyph
  }
  return { text, indent }
}

// Gecko can split long runs between a selector and its two operands.
// An isolated operand has a real advance. Keep each run short and put
// the same zero-width boundary used for sticky edits after a full token.
function segment(text) {
  const end = /[\udbc0-\udbff][\udc00-\udfff][\uea00-\uedff]{2}/g
  let start = 0, out = ''
  while (start + 4096 < text.length) {
    end.lastIndex = start + 4096
    if (!end.test(text)) break
    out += text.slice(start, end.lastIndex) + '\u2060'
    start = end.lastIndex
  }
  return out + text.slice(start)
}

export function compose(density = 1) {
  const scale = Math.round(density * 1024)
  let text = lines ? [] : '', recording, sealed = 0
  // Segment only once the immutable parts have been joined. Seal before
  // taking any mutable range's offset so later edits keep it valid.
  function seal() {
    if (!lines) {
      text = text.slice(0, sealed) + segment(text.slice(sealed))
      sealed = text.length
    }
    return text
  }
  function glyph(x, y, bank, u, v) {
    const g = token(bank, u, v)
    if (lines) return text.push([g, x, y])
    if (recording) recording.push([g, x, y])
    text += encode(g, x, y)
  }
  // Pack only pieces of one brush invocation into scanline order.
  // Never move a glyph across a layer, text run or hit record.
  function pack(start) {
    if (lines) {
      const group = text.splice(start)
      group.sort((a,b) => a[2] - b[2])
      for (const item of group) text.push(item)
    }
  }
  // WORD JOINER gives the shaper a zero-width boundary on either side
  // of a replaceData edit. Keep the rest of the long run intact.
  function begin() {
    if (recording) throw Error('Nested sticky regions')
    const glyphs = []
    recording = glyphs
    if (!lines) {
      text = seal() + '\u2060'
      sealed = text.length
    }
    const start = text.length
    return () => end(start,glyphs)
  }
  async function record(paint) {
    const stop = begin()
    await paint()
    return stop()
  }
  function end(start,glyphs) {
    seal()
    const length = text.length - start
    if (!lines) text += '\u2060'
    recording = undefined
    if (lines) {
      const parts = text.slice(start)
      return { start, length, at: dy => parts.map(([g,x,y]) => [g,x,y+dy]) }
    }
    return { start, length, at: dy => segment(glyphs.map(([g, x, y]) => encode(g, x, y + dy)).join('')) }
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
  // A line renderer may discard an anchor above the viewport. Prefer
  // the font's short vertical tiles on those runs.
  const vertical = lines ? Math.max(scale, 4096) : scale
  const axis = (span, dim, end) => pieces(10, [span, dim, dim ? vertical : scale, end < 8184], 2)
  function solid(x, y, w, h, bank, u) {
    if (!w && !h) return glyph(x, y, bank, u)
    const rows = axis(h, 1, y + h)
    for (const [dx, col] of axis(w, 0, x + w))
      for (const [dy, row] of rows) glyph(x+dx, y+dy, bank, col, row)
  }
  function paint(n, x, y, paper, focus) {
    const layers = layout(8, [n.w,n.h,n.parameter,n.shadow,focus,n.outline,n.ink,paper,n.icon ?? -1,n.px], 24)
    for (const [dx,dy,w,h,r,ink] of tuples(layers, 6)) {
      const start = text.length
      if (!w && !h) glyph(x+dx, y+dy, ink, r)
      else for (const [i,j,...piece] of tuples(layout(9, [w,h,r,ink], 42), 6))
        solid(x+dx+i, y+dy+j, ...piece)
      pack(start)
    }
  }
  function path(x, y, points, ink, fill) {
    const start = text.length
    for (const [dx,dy,h,index] of points) {
      if (fill) for (const [at,key] of axis(h, 2, 0)) glyph(x+dx, y+at, fill, key)
      glyph(x+dx, y+dy/4, ink, index)
    }
    pack(start)
  }
  function plane(kind, x, y, w, h, ink) {
    if (kind === -1) {
      const start = text.length
      solid(x, y, w, h, ink)
      return pack(start)
    }
    if (kind !== -2) throw Error('Invalid plane')
    const cols = pieces(12, [w, ...layout(11, [scale], 2, 1024)], 3)
    for (const [dy, shade] of tuples(layout(18, [h], 96, 1024), 2))
      for (const [dx, size, bank] of cols) {
        // Pixel snapping must not push an outer wash tile past its grant.
        const left = Math.round((x+dx)*density)/density
        glyph(Math.max(x, Math.min(left,x+w-size)), y+dy, bank, size, shade)
      }
  }
  function hit(code, x, y, right, bottom) {
    glyph(x, y, 3986, code)
    glyph(right, bottom, 3986, 0)
    return { key:cp(code), x, y, w:right-x, h:bottom-y }
  }
  return { line, hit, path, plane, paint, begin, record, seal, finish: () => text,
    append: part => { text = text.concat(part) }, get recording() { return !!recording } }
}
