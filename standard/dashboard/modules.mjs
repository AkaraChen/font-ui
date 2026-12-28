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

// The library is raw Lua, just like the application's records. Pasted
// bundles can replace any function with an @name record. A function
// receives only its measured operands. It returns an ordered batch of
// typed native requests, never executable text or host expressions.
const library = new Map()
export function schedulerLibrary(bundle) {
  for (const line of bundle.split('\x1e')) {
    const [name, source] = line.split('\x1f')
    library.set(name, continuation(name, source))
  }
}

function continuation(name, source) {
  const calls = new Map()
  return (...args) => {
    const input = args.map(String)
    const key = JSON.stringify(input)
    if (!calls.has(key)) {
      let reply
      try {
        reply = decode(measure(wire(source, input)), property, true)
        if (!reply) throw Error('Truncated response')
      } catch (e) {
        throw Error(name + ' ' + key + ' · ' + e.message)
      }
      if (calls.size >= 512) calls.clear()
      calls.set(key, reply)
    }
    return calls.get(key)
  }
}

const operations = ['push', 'pop', 'choose', 'toggle', 'all']
// Compatibility for bundles that still request the original set/stack
// operators. New reducers publish a snapshot and opaque continuation.
function legacy(n, prior) {
  const [op, stack, save, operand] = layout(27, operations.map(k => n[k] !== undefined), 4)
  if (op === undefined) throw Error('Missing transition')
  const value = prior === undefined ? n.initial || '' :
    transition(prior, op, operand ? n[operations[op]] : '')
  const [length, ...suffix] = layout(7, [stack, value.length, n.item?.length], 11)
  return { initial:value, dataKey:value.slice(0,length), tag:String.fromCharCode(...suffix),
    label:save ? value : undefined }
}

export async function load(bundle, pause, previous) {
  const handlers = new Map(), initial = new Map(), slots = new Map()
  const fragments = new WeakMap()
  const records = bundle.split('\x1e'), ids = new Set()
  // Only immutable initial frame bytes survive a source replacement.
  // Decode into fresh nodes, handlers and caches even on a hit. A failed
  // load cannot publish any of its newly read records.
  const inputs = new Map()
  const methods = new Map(library)
  function request(name, ...args) {
    if (!methods.has(name)) throw Error('Missing Lua continuation ' + name)
    return methods.get(name)(...args)
  }
  let root
  for (const [done, record] of records.entries()) {
    const [id, source] = record.includes('\x1f') ? record.split('\x1f') : ['main', record]
    if (ids.has(id)) throw Error('Duplicate module')
    if (id.startsWith('@')) {
      methods.set(id.slice(1), continuation(id, source))
      continue
    }
    ids.add(id)
    const cache = new Map()
    function shape(key = '', input) {
      const id = Array.isArray(key) ? JSON.stringify(key) : key
      if (!cache.has(id)) {
        const node = decode(input ?? measure(wire(source, key)), property, true)
        if (!node) throw Error('Truncated display list')
        cache.set(id, node)
      }
      return cache.get(id)
    }
    let n
    try {
      const notify = pause && (bytes => pause(done, records.length, bytes))
      const bytes = previous?.inputs.get(source) ?? await readSource(source, notify)
      n = shape('', bytes)
      inputs.set(source, Object.freeze(bytes))
    } catch (e) {
      throw Error(id + ' · ' + e.message, { cause: e })
    }
    if (!done) root = shape
    else if (n.listen) {
      for (const key of n.listen) {
        if (handlers.has(key)) throw Error('Duplicate event')
        handlers.set(key, { name:n.channel, shape, snapshot:n.dataKey !== undefined })
      }
      if (!initial.has(n.channel)) initial.set(n.channel, n.dataKey === undefined ? legacy(n) : n)
    } else {
      for (const [i,node] of (n.port ? [n] : n.children).entries()) {
        if (!node.port) throw Error('Missing port in ' + id)
        if (!slots.has(node.port)) slots.set(node.port, [])
        const resolve = key => n.port ? shape(key) : shape(key).children[i]
        slots.get(node.port).push({node, resolve, bind:n.bind, shape})
      }
    }
    await pause?.(done + 1, records.length)
  }

  function step(state, key) {
    const next = new Map(state)
    if (ids.size === 1) return next.set('', (state.get('') || '') + key)
    if (!handlers.has(key)) throw Error('Unbound input ' + key)
    const {name, shape, snapshot} = handlers.get(key)
    const prior = state.get(name).initial
    const n = shape(snapshot && prior ? [prior,key] : key)
    if (n.channel !== name) throw Error('Changed channel')
    return next.set(name, snapshot ? n : legacy(n, prior))
  }

  function project(state, yieldInput) {
    const values = new Map(), route = [], reads = []
    for (const [name,n] of state) {
      if (!name) continue
      if (n.label !== undefined) route.push(n.label)
      for (const k of n.dataKey) values.set(name + k, true)
      if (n.tag) for (const k of n.tag.split('\0')) values.set(name + k, true)
      values.set('\0'+name, n.dataKey)
    }
    // Track the actual inputs to binding and selection, including absent
    // signals. A cached child contributes its reads to its parent too.
    function read(k) {
      if (k !== undefined) reads.push(k)
      return values.get(k)
    }
    const binding = (n, bind) =>
      layout(20, [!!n.visible, read(n.visible), read(n.hidden), read(bind)], 2)
    async function get(port) {
      if (!slots.has(port)) throw Error('Unknown port ' + port)
      const results = []
      for (const {node, resolve, bind, shape} of slots.get(port)) {
        const [show, event] = binding(node, bind)
        if (!show) continue
        if (event) await yieldInput?.()
        const item = event ? resolve(String.fromCharCode(event)) : node
        if (item.active === 'call' || item.active === 'each') item.invoke = shape
        results.push(item)
      }
      return results
    }
    const tree = root(state.get(''))
    return { request, root:tree, line:tree.active === 'wrap' && root,
      get, enabled:n => binding(n)[0], values, read, reads, fragments,
      route:route.join('|') }
  }
  return { initial, step, project, inputs }
}
