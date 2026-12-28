const cp = String.fromCharCode
let pad = '\u01b0'.repeat(2048)
// Calls with runtime arguments can exhaust the ordinary Action budget
// even on a short source. Keep space for the source and cell prefix in
// a 32K browser run. No partial record is ever returned to the caller.
let argumentPad = '\u01b0'.repeat(27 * 1024)
// After the short transport probe, ask this face for its Lua run budget.
export function readBudget() {
  const units = advance('\ue815')
  if (!Number.isInteger(units) || units < 1 || units > 16) throw Error('Invalid font budget')
  pad = '\u01b0'.repeat(units * 1024)
}
// Some text engines word-segment even preformatted source. Use a
// reversible, one-codepoint Latin transport only if the probe needs it.
let latin = false
export function useLatinTransport() {
  latin = true
}
const aliases = '\n\r\t\v\f'
export function wire(source, events = '') {
  const body = Array.from(source, c => {
    const n = aliases.indexOf(c)
    if (n >= 0) return cp(0x1a0 + n)
    if (c < ' ' || c > '~') throw Error('Unsupported source character')
    return latin ? cp(c.charCodeAt(0) + 512) : c
  })
  if (!Array.isArray(events))
    return body.join('') + '\u0100' + events + (latin ? pad.slice(0, 256) : pad)
  if (events.length > 8) throw Error('Too many arguments')
  let args = '\u01b4'
  for (const arg of events) {
    args += '\u01b5'
    for (const b of new TextEncoder().encode(arg)) args += cp(0x1e00+b)
  }
  return body.join('') + args + '\u01b6' + argumentPad
}

export const mount = document.querySelector('main')
export const node = mount.firstChild
const range = new Range()
function width(i, j) {
  range.setStart(node, i)
  range.setEnd(node, j)
  return range.getBoundingClientRect().width
}

// Only finished selector triples may skip source execution. Check that
// the zero-advance hit marker consumes its operands (otherwise the first one
// alone advances 65px). Older faces can keep using the full calt path.
let placement
export function displayRun(text) {
  if (placement === undefined) {
    mount.classList.add('placed')
    node.data = '\u{100f92}\uea41\uea00'
    placement = width(0, node.length) === 0
  }
  mount.classList.toggle('placed', placement)
  if (node.data !== text) node.data = text
}

function borrow(text) {
  mount.classList.remove('placed')
  node.data = text
}

// Alternate ordinary and weighted cells. The first and last cells stay
// independent, so an exhausted budget cannot masquerade as an empty row.
function* read(input, count, incremental, packed = false) {
  const control = input.startsWith('\ue800') || input.codePointAt(0) >= 0xf9100
  const cell = control ? '\ue811' : '\u01b2'
  const pair = cell + (control ? '\ue814' : '\u01b3')
  // A growing prefix has to be shaped and verified from cell zero.
  // Reserve a full record on both source transports, including Latin.
  count ??= control ? 130 : 320
  let start = incremental && performance.now()
  function sample(i, length) {
    const raw = width(i, i + length)
    const n = Math.round(raw)
    if (Math.abs(n - raw) > 0.125) throw Error('Imprecise OpenType record at ' + i + ' (width ' + raw + ')')
    if (!i ? n === 129 : n === 130 || (n >= 131 && n < 131 + 130 * 128)) return n
    const error = Error('Incomplete OpenType record at ' + i + ' (width ' + raw + ')')
    error.emptyPrefix = i === 0 && raw === 0
    throw error
  }
  let prefix = []
  for (;;) {
    const run = cell + pair.repeat(count / 2 - 1) + cell + input
    borrow(run)
    sample(0, 1)
    const result = []
    for (let i = 1; i < count; i += 2) {
      if (i === count - 1) {
        if (width(i,i+1) === 130) return result
        break
      }
      const n = sample(i, 2)
      if (n === 130) return result
      const word = n - 131
      if (packed) {
        if (word >= 16384) throw Error('Truncated layout record')
        result.push(word >= 8192 ? word - 16384 : word)
      } else {
        result.push(word & 127)
        if ((word >> 7) === 129) return result
        if ((word >> 7) === 128) throw Error('Unexpected OpenType start')
        result.push(word >> 7)
      }
      if (result.length === prefix.length && prefix.some((v,j) => result[j] !== v))
        throw Error('Changed OpenType prefix')
      if (incremental && performance.now() - start >= 1000) {
        yield result.length
        borrow(run)
        start = performance.now()
      }
    }
    if (count === 4096) throw Error('Unterminated OpenType record')
    prefix = result
    count = Math.min(4096, count * 2)
  }
}

export function measure(input, count) {
  return read(input, count, false).next().value
}

// Some engines accept the Latin alphabet but split long argument runs.
// Only a missing start cell can trigger a shorter run. Replay the exact
// source and arguments from cell zero and require a complete reply before
// selecting this budget. Never resume from a partially measured record.
export function invoke(source, events) {
  const input = wire(source, events)
  try {
    return measure(input)
  } catch (error) {
    if (!latin || !Array.isArray(events) || !error.emptyPrefix || argumentPad.length <= 2048) throw error
    const compact = argumentPad.slice(0, 2048)
    const result = measure(input.slice(0, -argumentPad.length) + compact)
    argumentPad = compact
    return result
  }
}

export async function readSource(source, progress) {
  const reader = read(wire(source), undefined, latin && progress)
  for (;;) {
    const { done, value } = reader.next()
    if (done) return value
    await progress(value)
  }
}

// Key only by immutable wire input. Never cache mounted objects or state.
function memo(fn, capacity = 4096) {
  const cache = new Map()
  return (key, ...args) => {
    if (!cache.has(key)) {
      if (cache.size >= capacity) cache.clear()
      cache.set(key, Object.freeze(fn(key, ...args)))
    }
    return cache.get(key)
  }
}
export const project = memo(s => measure('\ue800' + s + '\ue801'))
export const advance = memo(run => {
  if (!run) return 0
  borrow(run)
  return width(0, run.length)
})

const keys = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
const codes = (value, base) =>
  Array.from(value, (k) => {
    const i = keys.indexOf(k)
    if (i < 0) throw Error('Invalid state key')
    return cp(base + i)
  }).join('')

export function transition(prior, kind, candidate) {
  return cp(...project(cp(0xe802 + kind) + codes(candidate, 0xe840) + codes(prior, 0xe880)))
}

// Both inputs are measured text advances. Four quotient digits are
// returned least significant first by the decimal ruler in the font.
export function ratio(width, unit, places = 0) {
  if (!Number.isInteger(+places) || +places < 0 || String(width).length + Number(places) > 10 || unit >= 1e7)
    throw Error('Ratio capacity')
  const x = (String(width) + '0'.repeat(places)).padStart(10, '0')
  const y = (String(unit) + '000').padStart(10, '0')
  let pairs = ''
  for (let i=9; i>=0; i--) pairs += cp(0xe830 + Number(y[i]), 0xe820 + Number(x[i]))
  const marks = project(pairs + '\ue812')
  if (marks.length !== 4) throw Error('Incomplete ratio')
  return Number(cp(...marks.slice().reverse()))
}

// A weighted pair is already a signed 14-bit word.
const records = memo((input, size, fuel) =>
  read(input + '\ue813'.repeat(fuel), 2 + 2 * size, false, true).next().value, 16384)

export function layout(op, args, size = 8, fuel = 512) {
  let input = String.fromCodePoint(0xf9100 + op)
  for (const arg of args) {
    const n = Number(arg ?? 0)
    if (!Number.isInteger(n) || n < -8192 || n >= 8192) throw Error('Layout capacity ' + op + ' / ' + n)
    input += String.fromCodePoint(0xf9000 + (n & 127), 0xf9000 + ((n >> 7) & 127))
  }
  try {
    return records(input, size, fuel)
  } catch (e) {
    throw Error('Layout ' + op + ' (' + args.slice(0, 12) + ') ' + e.message)
  }
}

// A terminal vector carries a single origin and step for its regular
// axis. A nonterminal contains more requests in wire order.
export function unfold(port, args, request, stride) {
  const count = Math.min(32, args[1] - args[0])
  const [more, ...data] = layout(port, args, 3 + stride*count, count <= 8 ? 768 : 2048)
  if (more) return tuples(data, request).flatMap(v => unfold(port, v, request, stride))
  const step = data.pop(), start = data.shift()
  return tuples(data, stride).map((v,i) => [start+i*step, ...v])
}

export function tuples(words, stride) {
  if (words.length % stride) throw Error('Invalid record size ' + words.length + '/' + stride)
  return Array.from({ length: words.length / stride }, (_, i) => words.slice(i * stride, (i + 1) * stride))
}
