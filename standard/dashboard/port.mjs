// A second native text measurement path for long frames. Glyphs carry
// seven bits each in their ink heights. The strip is never presented.
const probe = new OffscreenCanvas(8192, 130)
const ctx = probe.getContext('2d', { willReadFrequently: true })
ctx.font = '64px Standard'
ctx.textRendering = 'geometricPrecision'
const pad = '\u01b0'.repeat(16384)
const aliases = '\n\r\t\v\f'
export function wire(source, events = '') {
  return Array.from(source, c => {
    const n = aliases.indexOf(c)
    if (n >= 0) return String.fromCharCode(0x1a0 + n)
    if (c < ' ' || c > '~') throw Error('Unsupported source character')
    return c
  }).join('') + '\u0100' + events + '\u01b1' + pad
}

export function measure(input) {
  ctx.clearRect(0, 0, probe.width, probe.height)
  ctx.fillText(input, 0, probe.height)
  const { data } = ctx.getImageData(0, 0, probe.width, probe.height)
  const result = []
  for (let x = 0; x < probe.width; x += 2) {
    let lo = 0, hi = probe.height
    while (lo < hi) {
      const y = (lo + hi) >> 1
      if (data[4 * (y * probe.width + x) + 3] > 127) hi = y
      else lo = y + 1
    }
    const height = probe.height - lo
    if (!x && height === 130) continue
    if (x && height === 129) return result
    if (!x || height < 1 || height > 128) throw Error('Incomplete OpenType strip at ' + x)
    result.push(height - 1)
  }
  throw Error('Unterminated OpenType strip')
}

const keys = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
const codes = (value, base) => Array.from(value, k => {
  const i = keys.indexOf(k)
  if (i < 0) throw Error('Invalid state key')
  return String.fromCharCode(base + i)
}).join('')

export function transition(prior, op, candidate) {
  const kind = ['push', 'pop', 'choose', 'toggle', 'all'].indexOf(op)
  if (kind < 0) throw Error('Invalid transition')
  return String.fromCharCode(...measure('\ue800' + String.fromCharCode(0xe802 + kind) +
    codes(candidate, 0xe840) + codes(prior, 0xe880) + '\ue801\ue810'))
}

// Both inputs are measured text advances. Four quotient digits are
// returned least significant first by the decimal ruler in the font.
export function ratio(width, unit, places = 0) {
  if (!Number.isInteger(+places) || +places < 0 || String(width).length + Number(places) > 10 || unit >= 1e7)
    throw Error('Ratio capacity')
  const digits = (s, offset) => Array.from(s.padStart(10, '0')).reverse()
    .map(c => String.fromCharCode(offset + Number(c)))
  const x = digits(String(width) + '0'.repeat(places), 0xe820)
  const y = digits(String(unit) + '000', 0xe830)
  const pairs = x.map((g, i) => y[i] + g).join('')
  const marks = measure('\ue800' + pairs + '\ue812\ue801\ue810')
  if (marks.length !== 4) throw Error('Incomplete ratio')
  return Number(String.fromCharCode(...marks.reverse()))
}
