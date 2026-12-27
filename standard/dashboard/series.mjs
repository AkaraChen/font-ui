import { advance, project, ratio, layout, tuples, unfold } from './port.mjs'

// A relation is a list of row references. The only indices mounted by the
// layout are those returned by the font (records.py). A cell reference
// is one integer. Only measures use digit lists, with zero as a unit.
const cp = String.fromCharCode
const columns = s => layout(23, [s.length, ...s], s.length)
const verb = (s) => Array.from(s, (c) => cp(0xee00 + c.charCodeAt(0))).join('')
function extend(n, suffix) {
  return { ...n, letters: n.letters + suffix }
}

function indices(n, records, span) {
  if (records.length > 128) throw Error('Relation capacity')
  const op = verb(n.selectBy)
  const input = records
    .map((r, i) => {
      let line = op + cp(0xee80 + i)
      if (n.tag !== undefined) {
        const field = n.column ? r.children[columns([n.column])[0]].letters : r.tag
        for (let j = 0; j < Math.max(field.length, n.tag.length); j++)
          line += cp(0xef00 + (field.charCodeAt(j) || 0), 0xef80 + (n.tag.charCodeAt(j) || 0))
      } else if (n.column) {
        const width = span([r], n.column)
        if (width >= 4096) throw Error('Rank capacity')
        line += cp(0xf100 + (width >> 6), 0xf100 + (width & 63))
      }
      return line
    })
    .join('')
  return project(input)
}

// Serialized reads keep ports, dependencies and the single borrowed
// Text in wire order. A layer/row can yield between two Lua calls.
async function collect(items, invoke) {
  const values = []
  for (const item of items) values.push(await invoke(item))
  return values
}

export function prepare(model, view, pause) {
  async function resolve(node, width, record, depth = 0, subset) {
    if (!node.invoke) return node
    // A component may request another independent argument frame.
    // Forward its bindings unchanged and only mount the final result.
    const { invoke } = node
    const seen = new Set()
    for (;;) {
      const args = await collect(node.children, async arg => {
        if (arg.channel) return model.read('\0'+arg.channel) ?? ''
        if (arg.source) {
          // A second measurement is local to this invocation. The original
          // relation is still needed by other views and future resizes.
          const data = arg.source === subset?.port ? subset.items : await rows(arg.source, depth+1)
          if (arg.dataKey) return data.map(r => r.dataKey).join('')
          return String(span(data, arg.column))
        }
        if (arg.viewport === 'available') return String(width)
        if (arg.viewport) return String(view[arg.viewport])
        if (arg.column) return record.children[columns([arg.column])[0]].letters
        if (arg.letters !== undefined) return arg.letters
        throw Error('Missing component input')
      })
      await pause()
      const id = JSON.stringify(args)
      if (seen.has(id) || seen.size >= 128) throw Error('Circular component')
      seen.add(id)
      const request = node
      node = invoke(args)
      // Only replay the last request, including its original literals.
      // Earlier layout decisions, such as the column count, stay fixed.
      if (node.active === 'tracks' && request.children.some(arg => arg.source === node.item))
        return { ...node, binding:{ ...request, invoke } }
      if (node.active !== 'call') return node
    }
  }

  const sources = new Map()
  async function rows(port, depth = 0) {
    if (depth > 20) throw Error('Circular data port')
    const cached = sources.get(port)
    if (cached) {
      model.reads.push(...cached.reads)
      return cached.records
    }
    const start = model.reads.length
    const groups = await collect(await model.get(port), async node => {
      if (node.active === 'each') {
        const rowsOut = await collect(await rows(node.source, depth+1), async row => {
          const mapped = await resolve(node, undefined, row, depth)
          return mapped.children.map(c => c.inset === 'self' ? row : c)
        })
        return rowsOut.flat()
      }
      const n = await resolve(node, undefined, undefined, depth)
      if (!n.source) return [n]
      const data = await rows(n.source, depth + 1)
      if (n.active === 'refs') return n.children.flatMap(ref => {
        const [start,end] = columns([ref.column, ref.high])
        if (start < 0 || end < start || end >= data.length) throw Error('Invalid row range')
        return data.slice(start,end+1)
      })
      if (!n.selectBy) return data
      return indices(n, data, span).map((i) => data[i])
    })
    const records = groups.flat()
    sources.set(port, {records, reads:model.reads.slice(start)})
    return records
  }
  function span(records, spec) {
    const fields = columns(spec)
    let run = ''
    for (const r of records)
      for (const c of fields) {
        const value = c < 0 ? 1 : Number(r.children[c].letters)
        if (!Number.isInteger(value) || value < 0 || value > 1023) throw Error('Invalid magnitude')
        run += cp(0xea00 + value)
      }
    return Math.round(advance(run))
  }
  function label(n, data) {
    const width = span(data, n.column)
    const amount = n.divisor ? ratio(width, span(data, n.divisor), n.shift) : width
    const digits = Array.from(String(amount), (c) => cp(0xf200 + Number(c))).join('')
    return cp(...project(verb(n.summary) + digits))
  }
  return async function mount(input, parent, visible, width, subset) {
    const node = visible ? await resolve(input, width, input.record || parent, 0, subset) : input
    const record = node.record || parent
    const show = visible && model.enabled(node) &&
      (!node.selectBy || indices(node, [record], span).length)
    const column = node.source && !node.axis ? 0 : node.column
    const [target, ink, data, dest, field] = layout(21, [show, !!node.slot, !!record, column,
      node.rowFill, node.ink, record?.ink, node.labelFrom, !!node.series, !!node.axis,
      !!node.summary, !!node.source], 5)
    if (!target) return null
    if (target === 1) return model.get(node.slot)
    if (target === 2) return record.children[ink]
    const template = !data && (node.template || (node.port && node))
    const n = { ...node, record, ink, template }
    if (!data) return n
    if (n.inset) n.commands = await collect(await model.get(n.inset),
      async c => ({first:await resolve(c), invoke:c.invoke}))
    const templates = n.children, records = data === 2 ? [record] : await rows(n.source)
    const refs = layout(22, [templates.length, records.length, field], 32, 2048)
    const samples = field === -3 && await rows(n.series)
    if (samples) n.extent = span(records, n.column)
    n.children = []
    n[['children', 'ticks', 'layers'][dest]] = tuples(refs, 2).map(([j,i]) => {
      const c = templates[j]
      if (field === -1) return { ...c, template:c, record:records[i] }
      if (field === -2) return extend(c, label(n, records))
      if (field === -3) return { ...c, spans:samples.map(r => span([r], c.column)) }
      return extend(c, records[i].children[field].letters)
    })
    return n
  }
}

// Each continuation belongs to its source. Its payload is opaque and
// may depend on the result of the preceding Lua call.
function* records(chunks) {
  for (const {first,invoke} of chunks) {
    const seen = new Set()
    let page = first
    for (;;) {
      yield* page.children
      if (page.initial === undefined) break
      if (seen.has(page.initial) || seen.size >= 128) throw Error('Unfinished sequence')
      seen.add(page.initial)
      page = invoke([page.initial])
    }
  }
}

// Port 26 supplies sliding references, including the end conditions.
// Negative references index the second vector, starting at -1.
export async function plot(output, n, x, y, pause) {
  const { w, h, swatch, extent, layers } = n
  const k = layers.length
  const style = layers.flatMap(c => [c.swatch, c.stroke])
  const values = layers.map(c => c.spans)
  const [width, ...palette] = layout(17, [w, k, ...style], 1+3*k, 1024)
  const banks = tuples(palette, 3)
  const count = values[0].length
  const xs = layout(14, [width, count], count, 2048)
  const levels = []
  // Independent measures are single-value rows on the scale port.
  // Earlier programs send increments, accumulated within a k-tuple.
  const stride = n.active === 'levels' ? 1 : k
  const batch = +n.cap
  if (!Number.isSafeInteger(batch) || batch < 1 || batch*k > 12) throw Error('Invalid batch')
  for (let i=0; i<count; i+=batch) {
    const rows = xs.slice(i, i+batch)
    const input = rows.flatMap((_,j) => values.map(v => v[i+j]))
    levels.push(...tuples(layout(15, [h, extent, -stride, input.length/stride, ...input], input.length, 2048), k))
    await pause()
  }
  const paths = new Map()
  for (const command of records(n.commands)) {
    await pause()
    const j = +command.column
    if (!Number.isInteger(j) || j >= k) throw Error('Invalid layer record')
    if (command.active === 'trace') {
      if (j < 0 || command.item === undefined) throw Error('Invalid path source')
      const points = []
      const spans = layout(26, [count, command.curve], 24)
      for (const [length,mode,...refs] of tuples(spans, 8)) {
        for (let i=0; i<length; i++) {
          const args = refs.map(r => r < 0 ? levels[i + ~r][j] : xs[i+r])
          points.push(...unfold(16, [...args,mode], 7, 3))
          await pause()
        }
      }
      paths.set(command.item, points)
      continue
    }
    const dy = +command.py, ink = +command.px, size = +command.high
    if (![dy,ink,size].every(Number.isSafeInteger)) throw Error('Invalid layer record')
    if (j < 0) output.plane(j, x, y+dy, width, size, swatch)
    else {
      const path = paths.get(command.item ?? command.column)
      if (!path) throw Error('Missing path')
      output.path(x, y+dy, path, banks[j][ink], banks[j][size])
    }
  }
}
