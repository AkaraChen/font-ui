import { advance, project, ratio, layout, tuples } from './port.mjs'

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


// Each continuation belongs to its source. Its payload is opaque and
// may depend on the result of the preceding Lua call.
async function* records(chunks, pause) {
  for (const {first,invoke} of chunks) {
    const seen = new Set()
    let page = first
    for (;;) {
      yield* page.children
      if (page.initial === undefined) break
      if (seen.has(page.initial) || seen.size >= 128) throw Error('Unfinished sequence')
      seen.add(page.initial)
      await pause()
      page = invoke([page.initial])
    }
  }
}

// Collect the Lua paint requests before crossing the platform boundary.
// The adapter receives numeric arrays, never a component or a callback.
export async function chartRequest(n, pause) {
  const commands = []
  for await (const r of records(n.commands, pause)) commands.push(r.active === 'trace' ?
    {kind:'trace', path:r.item, series:+r.column, curve:+r.curve} :
    {kind:'brush', path:r.item ?? r.column, series:+r.column, offset:+r.py, ink:+r.px, size:+r.high})
  return {
    width:n.w, height:n.h, maximum:n.extent, grid:n.swatch,
    cumulative:n.active !== 'levels',
    series:n.layers.map(c => ({values:c.spans, fill:c.swatch, stroke:c.stroke})),
    commands
  }
}

// Only the next Lua reply can request more work.
export function bindings(model, view, {reply, batch, request, scope}) {
  const sources = new Map()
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
  function transfer(row, items) {
    for (const c of items) row.dest.push(c)
  }
  return {
    attach(c) {
      const shown = scope(c.node, c.available)[0]
      c.record = c.node.record || c.record
      reply(c, 'attach', shown, +!!c.node.invoke)
    },
    resolve(c) {
      c.invoke = c.node.invoke
      c.seen = new Set()
      reply(c, 'resolve', 'call')
    },
    arguments(c, task) {
      c.args = []
      batch(task, c.node.children.map(node => ({node, record:c.record, width:c.width,
        args:c.args, subset:c.subset, depth:c.depth})))
    },
    argument(c) {
      reply(c, 'argument', +!!c.node.source)
    },
    value(c) {
      const {node:n, record, args} = c
      if (n.channel) args.push(model.read('\0'+n.channel) ?? '')
      else if (n.source) args.push(n.dataKey ? c.source.map(r => r.dataKey).join('') : String(span(c.source,n.column)))
      else if (n.viewport) args.push(String(n.viewport === 'available' ? c.width : view[n.viewport]))
      else if (n.column) args.push(record.children[columns([n.column])[0]].letters)
      else if (n.letters !== undefined) args.push(n.letters)
      else throw Error('Missing component input')
    },
    invoke(c) {
      const id = JSON.stringify(c.args)
      if (c.seen.has(id) || c.seen.size >= 128) throw Error('Circular component')
      c.seen.add(id)
      const input = c.node
      c.node = c.invoke(c.args)
      if (input.children.some(arg => arg.source && arg.source === c.node.item))
        c.binding = { ...input, invoke:c.invoke }
      reply(c, 'resolve', c.node.active || '')
    },
    project(c) {
      const {node:n} = c
      const record = n.record || c.record
      const show = model.enabled(n) && (!n.selectBy || indices(n, [record], span).length)
      const column = n.source && !n.axis ? 0 : n.column
      const [target=0, ink, data=0, dest=0, field=-1] = layout(21, [show, !!n.slot, !!record, column,
        n.rowFill, n.ink, record?.ink, n.labelFrom, !!n.series, !!n.axis, !!n.summary, !!n.source], 5)
      const template = !data && (n.template || (n.port && n))
      c.projected = { ...n, binding:c.binding, record, ink, template }
      Object.assign(c, {record, field, destination:dest})
      reply(c, 'binding', target, data, target === 2 ? ink : field)
    },
    async slot(c, task) {
      if (c.depth > 48) throw Error('Circular slot')
      const nodes = await model.get(c.node.slot)
      batch(task, nodes.map(node => ({node, record:c.record, dest:c.dest,
        available:c.available, width:c.width, depth:c.depth+1})))
    },
    cell(c, task) {
      const cell = c.record.children[+task.column - 1]
      if (!cell) throw Error('Invalid field')
      c.dest.push(cell)
    },
    append(c) { c.dest.push(c.projected) },
    parent(c) { c.source = [c.record] },

    // Only completed vectors are shared. Publish also forwards the
    // dependency reads of a cached relation to its owning fragment.
    query(c, task) {
      const port = c.node[task.item]
      if (port === c.subset?.port) {
        c[task.item] = c.subset.items
        return
      }
      const cached = sources.get(port)
      if (cached) {
        model.reads.push(...cached.reads)
        c[task.item] = cached.records
        return
      }
      if (c.depth > 48) throw Error('Circular data port')
      const records = c[task.item] = []
      reply({port, records, depth:c.depth+1, start:model.reads.length}, 'query', port)
    },
    async members(c, task) {
      const rows = await model.get(c.port)
      batch(task, rows.map(node => ({node, depth:c.depth, dest:c.records})))
    },
    publish(c) {
      sources.set(c.port, {records:c.records, reads:model.reads.slice(c.start)})
    },
    source(c) { reply(c, 'sources', c.node.active || '') },
    relation(c) { reply(c, 'relation', +!!c.node.source, c.node.active || '', +!!c.node.selectBy) },
    literal(c) { c.dest.push(c.node) },
    copy(c) { transfer(c, c.source) },
    slice(c) {
      for (const ref of c.node.children) {
        const [start,end] = columns([ref.column, ref.high])
        if (start < 0 || end < start || end >= c.source.length) throw Error('Invalid row range')
        transfer(c, c.source.slice(start,end+1))
      }
    },
    select(c) { transfer(c, indices(c.node,c.source,span).map(i => c.source[i])) },
    each(c, task) {
      batch(task, c.source.map(record => ({node:c.node, record, depth:c.depth, dest:c.dest})))
    },
    keep(c) {
      transfer(c, c.node.children.map(n => n.inset === 'self' ? c.record : n))
    },
    async layers(c, task) {
      const commands = await model.get(c.node.inset)
      const dest = c.projected.commands = []
      batch(task, commands.map(node => ({node, method:node.invoke, depth:c.depth, dest})))
    },
    layer(c) { c.dest.push({first:c.node, invoke:c.method}) },
    join(c) {
      const {node, projected, source, field} = c
      const refs = layout(22, [node.children.length, source.length, field], 32, 2048)
      const result = request('instance',field,c.destination)
      projected.children = []
      const dest = projected[result.item] = []
      batch(result, tuples(refs,2).map(([j,i]) => ({
        node:node.children[j], record:source[i], group:c, dest
      })))
    },
    instances(c, task) {
      if (task.initial === undefined) c.projected.children = []
      else if (+task.initial <= (c.offset ?? 0)) throw Error('Invalid row continuation')
      c.offset = task.initial ?? 0
      reply(c,'rows',c.source.length,c.node.children.length,c.offset)
    },
    instance(c, task) {
      const template = c.node.children[+task.column - 1], record = c.source[+task.high - 1]
      if (!template || !record) throw Error('Invalid row reference')
      c.projected.children.push({...template, template, record})
    },
    caption(c) { c.dest.push(extend(c.node, c.record.children[c.group.field].letters)) },
    summary(c) { c.dest.push(extend(c.node, label(c.group.node,c.group.source))) },
    level(c) {
      const {projected,source,series} = c.group
      projected.extent ??= span(source,projected.column)
      c.dest.push({...c.node, spans:series.map(r => span([r], c.node.column))})
    }
  }
}
