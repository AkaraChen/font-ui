// A second native text measurement path for long frames. Glyphs carry
// seven bits each in their ink heights. The strip is never presented.
const probe = new OffscreenCanvas(8192, 130)
const ctx = probe.getContext('2d', { willReadFrequently: true })
ctx.font = '64px Standard'
ctx.textRendering = 'geometricPrecision'
const pad = '\u01b0'.repeat(8192)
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
  const kind = ['push', 'pop', 'choose', 'toggle'].indexOf(op)
  if (kind < 0) throw Error('Invalid transition')
  return String.fromCharCode(...measure('\ue800' + String.fromCharCode(0xe802 + kind) +
    codes(candidate, 0xe840) + codes(prior, 0xe880) + '\ue801\ue810'))
}
