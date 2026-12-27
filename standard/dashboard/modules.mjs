import { decode } from './decode.mjs'
import { wire, measure, readSource, transition, layout } from './port.mjs'

// Scalar extensions of the shared flow stream (controls.py). The names
// are ordinal wire fields. No text from the source is inspected here.
const fields = `
port slot px py wide high grow stretch grid outline shadow icon minWidth maxWidth
above below viewport inset channel initial listen toggle choose push pop all
visible hidden active inactive item source column summary series axis
stroke swatch labelFrom dataKey tag align bind rowFill breakAt cap selectBy divisor shift curve guides
`.trim().split(/\s+/)
function property(node, id, value) {
  if (!fields[id]) throw Error('Unsupported flow field')
  node[fields[id]] = value
}

const operations = ['push', 'pop', 'choose', 'toggle', 'all']
const channel = n => layout(27, operations.map(k => n[k] !== undefined), 4)

export async function load(bundle, pause) {
  const handlers = new Map(), initial = new Map(), slots = new Map()
  const fragments = new WeakMap()
  const records = bundle.split('\x1e'), ids = new Set()
  let root
  for (const [done, record] of records.entries()) {
    const [id, source] = record.includes('\x1f') ? record.split('\x1f') : ['main', record]
    if (ids.has(id)) throw Error('Duplicate module')
    ids.add(id)
    const cache = new Map()
    function shape(key = '', input) {
      if (!cache.has(key)) {
        const node = decode(input ?? measure(wire(source, key)), property, true)
        if (!node) throw Error('Truncated display list')
        cache.set(key, node)
      }
      return cache.get(key)
    }
    let n
    try {
      const notify = pause && (bytes => pause(done, records.length, bytes))
      n = shape('', await readSource(source, notify))
    } catch (e) {
      throw Error(id + ' · ' + e.message, { cause: e })
    }
    if (!done) root = shape
    else if (n.listen) {
      for (const key of n.listen) {
        if (handlers.has(key)) throw Error('Duplicate event')
        handlers.set(key, shape)
      }
      if (!initial.has(n.channel)) initial.set(n.channel, n.initial || '')
    } else {
      for (const [i,node] of (n.port ? [n] : n.children).entries()) {
        if (!node.port) throw Error('Missing port in ' + id)
        if (!slots.has(node.port)) slots.set(node.port, [])
        slots.get(node.port).push({ node, resolve:key => n.port ? shape(key) : shape(key).children[i], bind:n.bind })
      }
    }
    await pause?.(done + 1, records.length)
  }

  function step(state, key) {
    const next = new Map(state)
    if (ids.size === 1) return next.set('', (state.get('') || '') + key)
    if (!handlers.has(key)) throw Error('Unbound input ' + key)
    const n = handlers.get(key)(key)
    const [op,,, operand] = channel(n)
    if (op === undefined) throw Error('Missing transition')
    return next.set(n.channel, transition(state.get(n.channel), op, operand ? n[operations[op]] : ''))
  }

  function project(state) {
    const values = new Map(), route = new Map(), reads = []
    for (const shape of new Set(handlers.values())) {
      const n = shape(), name = n.channel, prior = state.get(name)
      const [, stack, save] = channel(n)
      const [length, ...suffix] = layout(7, [stack, prior.length, n.item?.length], 11)
      const current = prior.slice(0, length)
      if (save) route.set(name, prior)
      for (const k of current) values.set(name + k, true)
      for (const k of String.fromCharCode(...suffix).split('\0')) values.set(name + k, true)
      values.set('\0'+name, current)
    }
    // Track the actual inputs to binding and selection, including absent
    // signals. A cached child contributes its reads to its parent too.
    function read(k) {
      if (k !== undefined) reads.push(k)
      return values.get(k)
    }
    const binding = (n, bind) =>
      layout(20, [!!n.visible, read(n.visible), read(n.hidden), read(bind)], 2)
    function get(port) {
      if (!slots.has(port)) throw Error('Unknown port ' + port)
      return slots.get(port).flatMap(({node, resolve, bind}) => {
        const [show, event] = binding(node, bind)
        if (!show) return []
        return event ? resolve(String.fromCharCode(event)) : node
      })
    }
    return { root:root(state.get('')), get, enabled:n => binding(n)[0], values, read, reads, fragments,
      route:[...route.values()].join('|') }
  }
  return { initial, step, project }
}
