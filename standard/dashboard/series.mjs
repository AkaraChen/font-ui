import { advance, measure, ratio, layout, tuples } from './port.mjs'

// A relation is a list of row references. The only indices mounted by the
// layout are those returned by the font (records.py). A cell reference
// is one integer. Only measures use digit lists, with zero as a unit.
const cp = String.fromCharCode
const text = n => n.letters.join('')
const columns = s => layout(23, [s.length, ...s], s.length)
const verb = (s) => Array.from(s, (c) => cp(0xee00 + c.charCodeAt(0))).join('')
// The key includes the operator, all operands and membership pairs.
// Row references and mounted objects stay local to the current frame.
const projections = new Map()
function project(input) {
  if (!projections.has(input)) {
    if (projections.size >= 4096) projections.clear()
    projections.set(input, measure('\ue800' + input + '\ue801'))
  }
  return projections.get(input)
}
function extend(n, suffix) {
  return { ...n, letters: [...n.letters, ...suffix] }
}

function indices(n, records, state, span) {
  if (records.length > 128) throw Error('Relation capacity')
  if (n.cap && (!Number.isInteger(+n.cap) || +n.cap < 0 || +n.cap > 127)) throw Error('Window capacity')
  const op = verb(n.selectBy)
  const input = records
    .map((r, i) => {
      let line = op + cp(0xee80 + i)
      if (n.tag !== undefined) {
        const field = n.column ? text(r.children[columns([n.column])[0]]) : r.tag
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
  return project(input)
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
        return indices(n, data, model.values, span).map((i) => data[i])
      })
      sources.set(port, records)
    }
    return sources.get(port)
  }
  function span(records, spec) {
    const fields = columns(spec)
    let run = ''
    for (const r of records)
      for (const c of fields) {
        const value = c < 0 ? 1 : Number(text(r.children[c]))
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
  // projection.
  function matches(n, record) {
    return indices(n, [record], model.values, span).length > 0
  }
  // Projection destinations are selected by mount in the font. A join
  // is a list of references, so two mounts never share mutable layout.
  const projectors = [
    () => ({}),
    n => {
      const data = rows(n.source)
      const refs = layout(22, [n.children.length, data.length], 2*n.children.length*data.length, 1024)
      return {children:tuples(refs, 2).map(([j,i]) => ({...n.children[j], record:data[i]}))}
    },
    n => ({children:[extend(n.children[0], label(n))]}),
    (n,k) => ({children:[], ticks:rows(n.source).map(r => extend(n.children[0], text(r.children[k])))}),
    n => {
      const data = rows(n.series)
      return {children:[], extent:span(rows(n.source), n.column),
        layers:n.children.map(c => ({...c, spans:data.map(r => span([r], c.column))}))}
    },
    (n,k) => ({children:[extend(n.children[0], text(n.record.children[k]))]})
  ]
  function mount(node, parent, visible) {
    const record = node.record || parent
    const show = visible && model.enabled(node) && (!node.selectBy || matches(node, record))
    // Cells and axis labels take one whole column number. Source measures
    // go separately to port 23 and may exceed the scalar wire capacity.
    const column = node.source && !node.axis ? 0 : node.column
    const [target, op, k, ink] = layout(21, [show, !!node.slot, !!record, column, node.rowFill,
      node.ink, record?.ink, node.labelFrom, !!node.series, !!node.axis, !!node.summary, !!node.source], 4)
    if (!target) return []
    if (target === 1) return model.get(node.slot).map(child => ({child, record}))
    if (target === 2) return [{box:{...record.children[op]}}]
    const n = {...node, record, ink}
    return [{box:Object.assign(n, projectors[op](n,k))}]
  }
  return mount
}

// Subdivision returns more of the same packets or a terminal run.
function* contours(packet) {
  const [more, ...data] = layout(16, packet, 33, 1024)
  if (more) {
    for (const child of tuples(data, 7)) yield* contours(child)
  } else yield* tuples(data, 4)
}

export async function plot(output, n, x, y, pause) {
  const { h, layers } = n
  if (!Number.isInteger(+n.guides) || +n.guides < 0 || +n.guides > 127) throw Error('Guide capacity')
  const [width, ...tape] = layout(17, [n.w, h, n.guides, n.swatch, layers.length,
    ...layers.flatMap(c => [c.swatch, c.stroke])], 4+3*n.guides+18*layers.length, 1024)
  const banks = tuples(tape.splice(tape.length-3*layers.length), 3)
  const count = layers[0].spans.length
  const xs = layout(14, [width, count], count, 2048)
  const levels = []
  for (const i of xs.keys()) {
    levels.push(layout(15, [h, n.extent, layers.length, ...layers.map(c => c.spans[i])], layers.length))
    await pause()
  }
  const spans = tuples(layout(26, [count, n.curve], 42), 14)
  const runs = []
  function* points(j) {
    const vectors = [xs, levels.map(row => row[j])]
    for (const [length,mode,...fields] of spans) {
      const refs = tuples(fields, 2)
      for (let i=0; i<length; i++)
        yield* contours([...refs.map(([v,k]) => vectors[v][k+i]), mode])
    }
  }
  const ops = tuples(tape, 3)
  for (let i=0; i<ops.length; i++) {
    const [op,j,value] = ops[i]
    if (op === 1) output.solid(x, y+value, width, 1, j, 0)
    else if (op === 3) output.wash(x, y, width, h)
    else if (op === 2) {
      const steps = ops.slice(i+1, i+1+value)
      i += value
      const cached = runs[j], run = runs[j] ??= []
      for (const point of cached || points(j)) {
        if (!cached) run.push(point)
        const [dx,dy,depth,id] = point
        for (const [kind,k] of steps) {
          const bank = banks[j][k]
          if (kind === 4) output.bar(x+dx, y+h-depth, depth, bank)
          else if (kind === 5) output.glyph(x+dx, y+h+dy/4, bank, id)
          else throw Error('Invalid vector')
        }
        await pause()
      }
    } else throw Error('Invalid operation')
  }
}
