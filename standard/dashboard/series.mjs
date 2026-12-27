import { advance, measure, ratio, layout, tuples } from './port.mjs'

// A relation is a list of row references. The only indices mounted by the
// layout are those returned by the font (records.py). Column zero is the
// unit advance. Other digits address cells numbered from one in Lua.
const cp = String.fromCharCode
const text = (n) => n.letters.map((g) => cp(g.charCodeAt(0) % 128)).join('')
const verb = (s) => Array.from(s, (c) => cp(0xee00 + c.charCodeAt(0))).join('')
const project = (s) => measure('\ue800' + s + '\ue801')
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

export function prepare(model) {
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
    return Math.round(advance(run))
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

// A nonterminal result contains complete inputs for the next shaping
// pass. Terminal rows give local x/y, depth and paired outline offsets.
function* contours(packet) {
  const [more, ...data] = layout(16, packet, 33, 4096)
  if (more) {
    for (const child of tuples(data, 7)) yield* contours(child)
  } else yield* tuples(data, 4)
}

export function plot(output, n, x, y) {
  const { h, layers } = n
  if (!Number.isInteger(+n.guides) || +n.guides < 0 || +n.guides > 127) throw Error('Guide capacity')
  const chart = layout(17, [n.w, h, n.guides, n.swatch, layers.length,
    ...layers.flatMap(c => [c.swatch, c.stroke])], 16)
  const [width, rule] = chart
  for (const dy of chart.slice(2, 2 + Number(n.guides))) output.solid(x, y+dy, width, 1, rule, 0)
  const offset = 2 + Number(n.guides)
  const order = chart.slice(offset, offset + layers.length)
  const banks = tuples(chart.slice(offset + layers.length), 4)
  const count = layers[0].spans.length
  const xs = layout(14, [width, count], count, 4096)
  const levels = xs.map((_, i) => layout(15, [h, n.extent, layers.length,
    ...layers.map(c => c.spans[i])], layers.length, 2048))
  const strokes = []
  for (const j of order) {
    const [fill, stroke, page, slot] = banks[j]
    for (let i = 1; i < count; i++) {
      const packet = [xs[i-1], xs[i], levels[i-1][j], levels[i][j],
        levels[i-2]?.[j] ?? levels[i-1][j], levels[i+1]?.[j] ?? levels[i][j], n.curve]
      for (const [dx,dy,depth,id] of contours(packet)) {
        output.bar(x+dx, y+h-depth, depth, page, slot)
        output.glyph(String.fromCodePoint(256*fill+id), x+dx, y+h+dy/4)
        strokes.push([String.fromCodePoint(256*stroke+id), x+dx, y+h+dy/4])
      }
    }
  }
  output.wash(x, y, width, h)
  for (const line of strokes) output.glyph(...line)
}
