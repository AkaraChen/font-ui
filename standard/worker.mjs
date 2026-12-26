import { layout, decode } from './layout.mjs'

const surface = new OffscreenCanvas(1, 1)
const ctx = surface.getContext('2d')
const font = new FontFace('Standard', 'url(./Standard.ttf)')
const ready = font.load().then(face => self.fonts.add(face))
const aliases = '\n\r\t\v\f'
const family = '64px Standard'
const fuel = '\u01b0'.repeat(8192)

// One-to-one transport. Canvas would otherwise normalize LF and TAB to
// spaces. The Latin aliases share the exact same cmap glyphs as the bytes.
function wire(source) {
  return Array.from(source, c => {
    const n = aliases.indexOf(c)
    if (n >= 0) return String.fromCharCode(0x1a0 + n)
    if (c < ' ' || c > '~') throw Error('Unsupported source character')
    return c
  }).join('')
}

function shape(source, events) {
  const input = wire(source) + '\u0100' + events
  ctx.font = family
  ctx.textRendering = 'geometricPrecision'
  const result = []
  for (let i = 0; i < 128; i++) {
    // Clock only the output port. Every probe shapes the *entire* buffer.
    // 4 ink extents and a 21-bit advance carry seven 7-bit layout symbols.
    const m = ctx.measureText(input + String.fromCharCode(0x101 + i) + fuel)
    const bits = Math.round(m.width * 16) - 1
    if (bits < 0 || bits >= 2 ** 21) throw Error('Incomplete OpenType run')
    const bounds = [m.actualBoundingBoxLeft, m.actualBoundingBoxAscent,
      m.actualBoundingBoxRight, m.actualBoundingBoxDescent].map(v => Math.round(v) - 1)
    if (bounds.some(v => v < 0 || v > 127)) throw Error('Invalid font metrics')
    result.push(...bounds, bits >> 14, (bits >> 7) & 127, bits & 127)
    const root = decode(result)
    if (root) return root
  }
  throw Error('Layout exceeds output port')
}

let source, events, display, view, targets = []
async function update(data) {
  await ready
  let next = source, tape = events
  if ('source' in data) {
    next = data.source
    tape = ''
  } else if ('x' in data) {
    const hit = targets.findLast(t => data.x >= t.x && data.x < t.x + t.w &&
      data.y >= t.y && data.y < t.y + t.h)
    if (!hit) return
    tape += hit.key
  }
  const viewport = 'width' in data ? data : view
  const stream = next === source && tape === events ? display : shape(next, tape)
  const frame = layout(ctx, stream, viewport)
  view = viewport
  source = next
  events = tape
  display = stream
  targets = frame.targets
  const bitmap = surface.transferToImageBitmap()
  postMessage({ ...frame, bitmap }, [bitmap])
}

// Font loading is asynchronous. Serialize clicks, replacements and resizes.
// A failed shape leaves the last committed source and interaction state intact.
let queue = Promise.resolve()
onmessage = ({ data }) => {
  queue = queue.then(() => update(data)).catch(e => postMessage({ error: e.message }))
}
