import { ratio } from "./port.mjs"

// Data columns are native text runs returned by GSUB. The advance of a
// run of magnitude glyphs is its stacked span. No source or event access.
const cp = String.fromCharCode
const text = n => n.letters.map(g => cp(g.charCodeAt(0) % 128)).join('')
const format = value => String(value).replace(/\B(?=(\d{3})+(?!\d))/g, ',')
function extend(n, suffix) {
  return { ...n, letters:[...n.letters, ...[...suffix].map(c => cp(n.base + c.charCodeAt(0)))] }
}

export function prepare(ctx, model) {
  const sources = new Map()
  function rows(port, depth = 0) {
    if (depth > 20) throw Error('Circular data port')
    if (!sources.has(port)) {
      const records = model.get(port).flatMap(n => {
        if (!n.source) return [n]
        let records = rows(n.source, depth + 1)
        if (n.channel) records = records.filter(r => model.values.get(n.channel).includes(r.dataKey))
        if (n.inactive) records = records.filter(r => r.tag !== n.inactive)
        if (n.tag) records = records.filter(r => (n.column ? text(r.children[n.column - 1]) : r.tag) === n.tag)
        if (n.cap) records = records.slice(-n.cap)
        return records
      })
      sources.set(port, records)
    }
    return sources.get(port)
  }
  function units(c) {
    const value = Number(text(c))
    if (!Number.isInteger(value) || value < 0 || value > 1023) throw Error('Invalid magnitude')
    return cp(0xea00 + value)
  }
  function span(cells) {
    return Math.round(ctx.measureText(cells.map(units).join('')).width)
  }
  function summary(n, records) {
    const cells = records.map(r => r.children[n.column - 1])
    if (n.summary === 'first') return text(cells[0])
    if (n.summary === 'last') return text(cells.at(-1))
    if (n.summary === 'count') return format(records.length)
    if (n.summary === 'sum') return format(span(cells))
    const stacks = records.map(r => r.children.slice(1))
    const width = span(stacks.flat())
    if (n.summary === 'mean') return format(ratio(width, records.length))
    if (n.summary === 'share') return ratio(span(cells), width, true) + '%'
    const spans = stacks.map(span), peak = Math.max(...spans)
    if (n.summary === 'peak') return format(peak)
    if (n.summary === 'peakLabel') return text(cells[spans.indexOf(peak)])
    throw Error('Unknown label projection')
  }
  return node => {
    const n = {...node}
    if (n.record && n.column && !n.source) {
      return {...n.record.children[n.column - 1]}
    }
    if (n.record && n.rowFill) n.ink = n.record.ink
    if (n.series) {
      const records = rows(n.series)
      n.layers = n.children.map(c => ({ ...c,
        spans:records.map(r => span([r.children[c.column - 1]])) }))
      n.children = []
    } else if (n.axis) {
      n.ticks = rows(n.source).map(r => extend(n.children[0], text(r.children[n.column - 1])))
      n.children = []
    } else if (n.summary) {
      n.children = [extend(n.children[0], summary(n, rows(n.source)))]
    } else if (n.source) {
      n.children = rows(n.source).flatMap(record => n.children.map(c => ({...c, record})))
    }
    return n
  }
}

// Snap text anchors to equally spaced data positions, allowing the two
// outer labels to move inward without colliding with adjacent labels.
export function ticks(node, width, measure) {
  const span = node.ticks.length - 1
  let steps = Math.max(1, Math.min(span, Math.floor(width / node.axis)))
  while (steps > 1 && Math.floor(span / steps) * width < (node.axis - 2) * span) steps--
  return Array.from({length:steps + 1}, (_, i) => {
    const k = Math.round(span * i / steps)
    const label = measure(node.ticks[k])
    const x = Math.floor(width * k / span - label.natural / 2)
    label.x = Math.max(0, Math.min(width - label.natural, x))
    return label
  })
}

// Monotone cubic interpolation, in logical units. All ink comes from
// native glyphs. The same 2px chord bank works at any device density.
function interpolate(v, i, t) {
  const a = v[i], delta = v[i + 1] - a
  const tangent = d => d * delta > 0 ? 2 * d * delta / (d + delta) : 0
  const u = i ? tangent(a - v[i - 1]) : delta
  const w = i + 2 < v.length ? tangent(v[i + 2] - v[i + 1]) : delta
  return a + t * (u + t * (3 * delta - 2 * u - w + t * (u + w - 2 * delta)))
}
export function plot(ctx, n, x, y) {
  const { h, layers } = n, width = n.w - n.w % 2, base = y + h
  const count = layers[0].spans.length
  const ordinates = Array(count).fill(0)
  for (const {spans} of layers) spans.forEach((v, i) => { ordinates[i] += v })
  const scale = (h - 6) / Math.max(1, ...ordinates)
  const strokes = []
  function fit(g, l, t, sx, sy) {
    ctx.save()
    ctx.translate(l, t)
    ctx.scale(sx, sy)
    ctx.fillText(cp(g), 0, 0)
    ctx.restore()
  }
  for (let k = 0; k <= 4; k++)
    fit(0xe480 + (n.swatch - 1) * 5, x, y + k * h / 4, width / 64, 1 / 64)
  for (let j = layers.length - 1; j >= 0; j--) {
    const {swatch, stroke} = layers[j]
    let last = Math.round(ordinates[0] * scale * 4) / 4, left = 0
    for (let i = 0; i < count - 1; i++) {
      const right = 2 * Math.round(width * (i + 1) / (count - 1) / 2)
      for (let pos = left; pos < right; pos += 2) {
        const t = (pos + 2 - left) / (right - left)
        let level = 0
        for (let k = 0; k <= j; k++) level += interpolate(layers[k].spans, i, t)
        let rise = Math.min(h, level * scale) - last
        const short = Math.abs(rise) <= 4
        rise = short ? Math.round(rise * 4) / 4 : Math.round(rise)
        const code = 204 + (short ? rise * 4 : rise + Math.sign(rise) * 12)
        const depth = Math.floor(Math.min(last, last + rise))
        if (depth > 0) fit(0xe900 + swatch, x + pos, base - depth, 1, depth / 64)
        ctx.fillText(String.fromCodePoint(0xf0000 + swatch * 1024 + code), x + pos, base - last)
        strokes.push([String.fromCodePoint(0xf0200 + stroke * 1024 + code), x + pos, base - last])
        last += rise
      }
      left = right
    }
    layers[j].spans.forEach((v, i) => { ordinates[i] -= v })
  }
  for (let dy = 0; dy < h; dy += 4)
    fit(0xe920 + Math.floor(47 * dy / (h - 4)), x, y + dy, width / 64, 1)
  for (const line of strokes) ctx.fillText(...line)
}
