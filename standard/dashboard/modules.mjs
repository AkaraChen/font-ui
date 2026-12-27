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

export async function load(bundle, pause) {
  const sources = new Map(), cache = new Map()
  function shape(id, events = '', initialStream) {
    const k = id + '\x1f' + events
    if (!cache.has(k)) {
      try {
        const stream = initialStream ?? measure(wire(sources.get(id), events))
        const node = decode(stream, property, true)
        if (!node) throw Error('Truncated display list')
        cache.set(k, node)
      } catch (e) {
        throw Error(id + ' · ' + e.message, { cause: e })
      }
    }
    return cache.get(k)
  }
  for (const record of bundle.split('\x1e')) {
    const [id, source] = record.includes('\x1f') ? record.split('\x1f') : ['main', record]
    if (sources.has(id)) throw Error('Duplicate module')
    sources.set(id, source)
  }
  const ids = [...sources.keys()]
  async function prepare(id, done) {
    let stream
    try {
      stream = await readSource(sources.get(id), pause && (bytes => pause(done, ids.length, bytes)))
    } catch (e) {
      throw Error(id + ' · ' + e.message, { cause: e })
    }
    const node = shape(id, '', stream)
    if (pause) await pause(done + 1, ids.length)
    return node
  }
  const initial = new Map(), handlers = new Map(), slots = new Map()
  function add(port, node, id, index) {
    if (!port) throw Error('Missing port in ' + id)
    if (!slots.has(port)) slots.set(port, [])
    slots.get(port).push({ node, id, index })
  }
  for (let i = 1; i < ids.length; i++) {
    const id = ids[i]
    const n = await prepare(id, i - 1)
    if (n.listen) {
      for (const key of n.listen) {
        if (handlers.has(key)) throw Error('Duplicate event')
        handlers.set(key, id)
      }
      if (!initial.has(n.channel)) initial.set(n.channel, n.initial || '')
    } else if (n.port) add(n.port, n, id)
    else n.children.forEach((child, i) => add(child.port, child, id, i))
  }
  await prepare(ids[0], ids.length - 1)

  const operations = ['push', 'pop', 'choose', 'toggle', 'all']
  const channel = n => layout(27, operations.map(k => n[k] !== undefined), 4)
  function step(state, key) {
    const next = new Map(state)
    if (ids.length === 1) {
      next.set('', (state.get('') || '') + key)
      return next
    }
    const id = handlers.get(key)
    if (!id) throw Error('Unbound input ' + key)
    const n = shape(id, key)
    const prior = state.get(n.channel)
    const [op,,, operand] = channel(n)
    if (op === undefined) throw Error('Missing transition')
    next.set(n.channel, transition(prior, op, operand ? n[operations[op]] : ''))
    return next
  }

  function project(state) {
    const signals = new Set(), values = new Map(), route = new Map()
    for (const id of new Set(handlers.values())) {
      const n = shape(id), name = n.channel, prior = state.get(name)
      const [, stack, save] = channel(n)
      const [length, back, mode] = layout(7, [stack, prior.length, n.item?.length], 3)
      const current = prior.slice(0, length)
      if (save) route.set(name, prior)
      for (const k of current) signals.add(name + k)
      if (back) signals.add(name + 'Back')
      signals.add(name + ['Empty', 'Full', 'Mixed'][mode])
      values.set(name, current)
    }
    const binding = n => layout(20, [!!n.visible, signals.has(n.visible), signals.has(n.hidden), signals.has(n.bind)], 2)
    const enabled = n => binding(n)[0]
    function get(port) {
      if (!slots.has(port)) throw Error('Unknown port ' + port)
      return slots.get(port).filter(({node}) => enabled(node)).map(({node, id, index}) => {
        const def = shape(id)
        const event = binding(def)[1]
        if (!event) return node
        const active = shape(id, String.fromCharCode(event))
        return index === undefined ? active : active.children[index]
      })
    }
    const root = shape(ids[0], state.get('') || '')
    return { root, get, enabled, signals, values, handlers, route:[...route.values()].join('|') }
  }
  return { initial, step, project }
}
