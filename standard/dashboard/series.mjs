import { measure, ratio } from './port.mjs'

// A relation is a list of row references. The only indices mounted by the
// layout are those returned by the font (records.py). Column zero is the
// unit advance. Other digits address cells numbered from one in Lua.
const cp = String.fromCharCode
const text = (n) => n.letters.map((g) => cp(g.charCodeAt(0) % 128)).join('')
const verb = (s) => Array.from(s, (c) => cp(0xee00 + c.charCodeAt(0))).join('')
const project = (s) => measure('\ue800' + s + '\ue801\ue810')
function extend(n, suffix) {
  return { ...n, letters: [...n.letters, ...[...suffix].map((c) => cp(n.base + c.charCodeAt(0)))] }
}

function indices(n, records, state, span, cache) {
  if (records.length > 128) throw Error('Relation capacity')
  if (n.cap && (!Number.isInteger(+n.cap) || +n.cap < 0 || +n.cap > 127)) throw Error('Window capacity')
  const op = verb(n.selectBy)
  const input = records
    .map((r, i) => {
      let line = op + cp(0xee80 + i)
      if (n.tag !== undefined) {
        const field = n.column ? text(r.children[n.column - 1]) : r.tag
        for (let j = 0; j < Math.max(field.length, n.tag.length); j++)
          line += cp(0xef00 + (field.charCodeAt(j) || 0), 0xef80 + (n.tag.charCodeAt(j) || 0))
      } else if (n.column) {
        const width = span([r], n.column)
        if (width >= 4096) throw Error('Rank capacity')
        line += cp(0xf100 + (width >> 6), 0xf100 + (width & 63))
      }
      if (n.channel) {
        for (const c of state.get(n.channel))
          line += cp(0xf180 + r.dataKey.charCodeAt(0), 0xef80 + c.charCodeAt(0))
      }
      if (n.cap) line += cp(0xf000 + records.length - 1 - i, 0xf080 + Number(n.cap))
      return line
    })
    .join('')
  if (!cache.has(input)) cache.set(input, project(input))
  return cache.get(input)
}

export function prepare(ctx, model) {
  const sources = new Map()
  function rows(port, depth = 0) {
    if (depth > 20) throw Error('Circular data port')
    if (!sources.has(port)) {
      const records = model.get(port).flatMap((n) => {
        if (!n.source) return [n]
        const data = rows(n.source, depth + 1)
        if (!n.selectBy) return data
        return indices(n, data, model.values, span, tests).map((i) => data[i])
      })
      sources.set(port, records)
    }
    return sources.get(port)
  }
  function span(records, columns) {
    let run = ''
    for (const r of records)
      for (const c of columns) {
        const value = c === '0' ? 1 : Number(text(r.children[c - 1]))
        if (!Number.isInteger(value) || value < 0 || value > 1023) throw Error('Invalid magnitude')
        run += cp(0xea00 + value)
      }
    return Math.round(ctx.measureText(run).width)
  }
  function label(n) {
    const data = rows(n.source)
    const width = span(data, n.column)
    const amount = n.divisor ? ratio(width, span(data, n.divisor), n.shift) : width
    const digits = Array.from(String(amount), (c) => cp(0xf200 + Number(c))).join('')
    return cp(...project(verb(n.summary) + digits))
  }
  // Conditional children of a repeated record use the same one-row
  // projection. Reuse identical requests only within this layout.
  const tests = new Map()
  function matches(n, record) {
    return indices(n, [record], model.values, span, tests).length > 0
  }
  function resolve(node) {
    const n = { ...node }
    if (n.record && n.column && !n.source) return { ...n.record.children[n.column - 1] }
    if (n.record && n.rowFill) n.ink = n.record.ink
    if (n.labelFrom) {
      n.children = [extend(n.children[0], text(n.record.children[n.labelFrom - 1]))]
    } else if (n.series) {
      const records = rows(n.series)
      n.extent = span(rows(n.source), n.column)
      n.layers = n.children.map((c) => ({ ...c, spans: records.map((r) => span([r], c.column)) }))
      n.children = []
    } else if (n.axis) {
      n.ticks = rows(n.source).map((r) => extend(n.children[0], text(r.children[n.column - 1])))
      n.children = []
    } else if (n.summary) {
      n.children = [extend(n.children[0], label(n))]
    } else if (n.source) {
      n.children = rows(n.source).flatMap((record) => n.children.map((c) => ({ ...c, record })))
    }
    return n
  }
  return { resolve, matches }
}

// Snap text anchors to equally spaced data positions, allowing the two
// outer labels to move inward without colliding with adjacent labels.
export function ticks(node, width, measure) {
  const span = node.ticks.length - 1
  let steps = Math.max(1, Math.min(span, Math.floor(width / node.axis)))
  while (steps > 1 && Math.floor(span / steps) * width < (node.axis - 2) * span) steps--
  return Array.from({ length: steps + 1 }, (_, i) => {
    const k = Math.round((span * i) / steps)
    const label = measure(node.ticks[k])
    const x = Math.floor((width * k) / span - label.natural / 2)
    label.x = Math.max(0, Math.min(width - label.natural, x))
    return label
  })
}

// The face supplies all coefficients, glyphs and attachment offsets. Only
// these immutable type metrics are shared between instances of a program.
const profiles = new Map()
function profile(base, id, read) {
  const selector = base + Number(id) - 1
  if (!profiles.has(selector)) {
    const data = measure(cp(0xe800, selector, 0xe801, 0xe810) + '\u01b0'.repeat(4096))
    let i = 0
    const byte = () => data[i++]
    const word = () => byte() * 128 + byte()
    const glyph = () => String.fromCodePoint(byte() * 16384 + word())
    const value = read(byte, word, glyph)
    if (i !== data.length) throw Error('Invalid placement profile')
    profiles.set(selector, value)
  }
  return profiles.get(selector)
}

const basis = (id) =>
  profile(0xf301, id, (byte, word) => ({
    pitch: byte(),
    inset: byte(),
    anchors: Array.from({ length: word() }, () => Array.from({ length: 5 }, () => (word() - 8192) / 4096))
  }))
const surface = (id) =>
  profile(0xf310, id, (byte, word, glyph) => ({
    unit: byte(),
    rule: glyph(),
    step: byte(),
    bands: Array.from({ length: byte() }, glyph)
  }))
const attachments = (base, id) =>
  profile(base, id, (byte, word, glyph) => ({
    unit: byte(),
    body: glyph(),
    entries: Array.from({ length: word() }, () => ({ offset: (word() - 8192) / 4, glyph: glyph() }))
  }))

// Snap to the closest attachment supplied by the face, including at the
// extremes. Do not extrapolate into unassigned glyph IDs.
function nearest(entries, offset) {
  let lo = 0,
    hi = entries.length - 1
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (2 * offset < entries[mid].offset + entries[mid + 1].offset) hi = mid
    else lo = mid + 1
  }
  return lo
}
const at = (table, x) => table[Math.round(Math.max(0, Math.min(1, x)) * (table.length - 1))]
function positions(spans, anchors) {
  const offsets = spans.map((value, i) => {
    const l = spans[i - 1],
      r = spans[i + 1]
    if (i === 0) return r - value
    if (i === spans.length - 1) return value - l
    return l === r ? 0 : (r - l) * at(anchors, (value - l) / (r - l))[4]
  })
  return (i, weights) =>
    weights[0] * spans[i] + weights[1] * spans[i + 1] + weights[2] * offsets[i] + weights[3] * offsets[i + 1]
}

export function plot(ctx, n, x, y) {
  const { h, layers } = n,
    base = y + h
  const { pitch, inset, anchors } = basis(n.curve)
  const { unit, rule, step, bands } = surface(n.swatch)
  if (!Number.isInteger(+n.guides) || +n.guides > 127 || +n.guides < 0 || !pitch || !step)
    throw Error('Invalid placement constraints')
  const width = n.w - (n.w % pitch)
  const count = layers[0].spans.length
  const scale = (h - inset) / Math.max(1, n.extent)
  const strokes = []
  function fit(g, l, t, sx, sy) {
    ctx.save()
    ctx.translate(l, t)
    ctx.scale(sx, sy)
    ctx.fillText(g, 0, 0)
    ctx.restore()
  }
  for (let k = 0; k < n.guides; k++)
    fit(rule, x, y + (k * h) / Math.max(1, n.guides - 1), width / unit, 1 / unit)
  const levels = layers.map((c) => positions(c.spans, anchors))
  for (let j = layers.length - 1; j >= 0; j--) {
    const fill = attachments(0xf320, layers[j].swatch)
    const stroke = attachments(0xf330, layers[j].stroke)
    const height = (i, t) => {
      const weights = at(anchors, t)
      let span = 0
      for (let k = 0; k <= j; k++) span += levels[k](i, weights)
      return Math.min(h, span * scale)
    }
    let last = height(0, 0),
      left = 0
    for (let i = 0; i < count - 1; i++) {
      const right = pitch * Math.round((width * (i + 1)) / (count - 1) / pitch)
      for (let pos = left; pos < right; pos += pitch) {
        const index = nearest(fill.entries, height(i, (pos + pitch - left) / (right - left)) - last)
        const { offset, glyph } = fill.entries[index]
        const depth = Math.floor(Math.min(last, last + offset))
        if (depth > 0) fit(fill.body, x + pos, base - depth, 1, depth / fill.unit)
        ctx.fillText(glyph, x + pos, base - last)
        strokes.push([stroke.entries[index].glyph, x + pos, base - last])
        last += offset
      }
      left = right
    }
  }
  for (let dy = 0; dy < h; dy += step) fit(at(bands, dy / (h - step)), x, y + dy, width / unit, 1)
  for (const line of strokes) ctx.fillText(...line)
}
