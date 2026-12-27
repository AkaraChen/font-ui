let pad = '\u01b0'.repeat(2048)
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
  return (
    Array.from(source, (c) => {
      const n = aliases.indexOf(c)
      if (n >= 0) return String.fromCharCode(0x1a0 + n)
      if (c < ' ' || c > '~') throw Error('Unsupported source character')
      return latin ? String.fromCharCode(c.charCodeAt(0) + 512) : c
    }).join('') +
    '\u0100' +
    events +
    (latin ? pad.slice(0, 256) : pad)
  )
}

export const mount = document.querySelector('main')
export const node = mount.firstChild
const range = new Range()
function width(i, j) {
  range.setStart(node, i)
  range.setEnd(node, j)
  return range.getBoundingClientRect().width
}

// Alternate ordinary and weighted cells. The first and last cells stay
// independent, so an exhausted budget cannot masquerade as an empty row.
function* read(input, count, incremental) {
  const control = input.startsWith('\ue800') || input.codePointAt(0) >= 0xf9100
  const cell = control ? '\ue811' : '\u01b2'
  const pair = cell + (control ? '\ue814' : '\u01b3')
  count ??= control ? 130 : latin ? 64 : 320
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
    node.data = run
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
      result.push(word & 127)
      if ((word >> 7) === 129) return result
      if ((word >> 7) === 128) throw Error('Unexpected OpenType start')
      result.push(word >> 7)
      if (i < prefix.length && (result[i-1] !== prefix[i-1] || result[i] !== prefix[i]))
        throw Error('Changed OpenType prefix')
      if (incremental && performance.now() - start >= 1000) {
        yield result.length
        node.data = run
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

export async function readSource(source, progress) {
  const reader = read(wire(source), undefined, latin && progress)
  for (;;) {
    const { done, value } = reader.next()
    if (done) return value
    await progress(value)
  }
}

// Only immutable measurements of display glyphs and magnitudes are cached.
const widths = new Map()
export function advance(run) {
  if (!run.length) return 0
  if (!widths.has(run)) {
    if (widths.size >= 4096) widths.clear()
    node.data = run
    widths.set(run, width(0, run.length))
  }
  return widths.get(run)
}

const keys = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
const codes = (value, base) =>
  Array.from(value, (k) => {
    const i = keys.indexOf(k)
    if (i < 0) throw Error('Invalid state key')
    return String.fromCharCode(base + i)
  }).join('')

export function transition(prior, kind, candidate) {
  return String.fromCharCode(
    ...measure(
      '\ue800' +
        String.fromCharCode(0xe802 + kind) +
        codes(candidate, 0xe840) +
        codes(prior, 0xe880) +
        '\ue801'
    )
  )
}

// Both inputs are measured text advances. Four quotient digits are
// returned least significant first by the decimal ruler in the font.
export function ratio(width, unit, places = 0) {
  if (!Number.isInteger(+places) || +places < 0 || String(width).length + Number(places) > 10 || unit >= 1e7)
    throw Error('Ratio capacity')
  const digits = (s, offset) =>
    Array.from(s.padStart(10, '0'))
      .reverse()
      .map((c) => String.fromCharCode(offset + Number(c)))
  const x = digits(String(width) + '0'.repeat(places), 0xe820)
  const y = digits(String(unit) + '000', 0xe830)
  const pairs = x.map((g, i) => y[i] + g).join('')
  const marks = measure('\ue800' + pairs + '\ue812\ue801')
  if (marks.length !== 4) throw Error('Incomplete ratio')
  return Number(String.fromCharCode(...marks.reverse()))
}

// Typed layout records. Cache by the entire immutable request, including
// the selector, measurements and any state the caller passed in.
const records = new Map()
export function layout(op, args, size = 8, fuel = 512) {
  let input = String.fromCodePoint(0xf9100 + op)
  for (const arg of args) {
    const n = Number(arg ?? 0)
    if (!Number.isInteger(n) || n < -8192 || n >= 8192) throw Error('Layout capacity ' + op + ' / ' + n)
    input += String.fromCodePoint(0xf9000 + (n & 127), 0xf9000 + ((n >> 7) & 127))
  }
  if (!records.has(input)) {
    let bytes
    try {
      bytes = measure(input + '\ue813'.repeat(fuel), 2 + 2 * size)
    } catch (e) {
      throw Error('Layout ' + op + ' (' + args.slice(0, 12) + ') ' + e.message)
    }
    if (bytes.length % 2) throw Error('Truncated layout record')
    const result = []
    for (let i = 0; i < bytes.length; i += 2)
      result.push(((bytes[i] + 128 * bytes[i + 1] + 8192) % 16384) - 8192)
    if (records.size >= 16384) records.clear()
    records.set(input, result)
  }
  return records.get(input)
}

export function tuples(words, stride) {
  if (words.length % stride) throw Error('Invalid record size ' + words.length + '/' + stride + ' ' + words.slice(0,12))
  return Array.from({ length: words.length / stride }, (_, i) => words.slice(i * stride, (i + 1) * stride))
}
