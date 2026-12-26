const pad = '\u01b0'.repeat(16384)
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
    (latin ? pad.slice(0, 2048) : pad)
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

// These substitutions may share one cluster. Prefix one independent cell
// per output byte instead of trying to split ligatures with a DOM Range.
// Keep Latin and private-use probes in the script run of their payload.
export function measure(input, count = input.startsWith('\ue800') ? 130 : 320) {
  const cell = input.startsWith('\ue800') ? '\ue811' : '\u01b2'
  node.data = cell.repeat(count) + input
  const result = []
  for (let i = 0; i < count; i++) {
    const raw = width(i, i + 1)
    const n = Math.round(raw)
    if (Math.abs(n - raw) > 0.125) throw Error('Imprecise OpenType record at ' + i + ' (width ' + raw + ')')
    if (i === 0 && n === 129) continue
    if (i && n === 130) return result
    if (!i || n < 1 || n > 128) {
      const error = Error('Incomplete OpenType record at ' + i + ' (width ' + raw + ')')
      error.emptyPrefix = i === 0 && raw === 0
      throw error
    }
    result.push(n - 1)
  }
  if (count < 4096) return measure(input, Math.min(4096, count * 2))
  throw Error('Unterminated OpenType record')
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

export function profilePage(selector, index) {
  const page = String.fromCharCode(selector, 0xf380 + index)
  return measure('\ue800' + page + '\ue801' + '\ue813'.repeat(256), 66)
}

const keys = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
const codes = (value, base) =>
  Array.from(value, (k) => {
    const i = keys.indexOf(k)
    if (i < 0) throw Error('Invalid state key')
    return String.fromCharCode(base + i)
  }).join('')

export function transition(prior, op, candidate) {
  const kind = ['push', 'pop', 'choose', 'toggle', 'all'].indexOf(op)
  if (kind < 0) throw Error('Invalid transition')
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
