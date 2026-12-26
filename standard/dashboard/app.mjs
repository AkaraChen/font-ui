// The browser lends one surface, the viewport and input. Only the worker
// owns the layout. Resolve clicks against the exact presented frame.
const canvas = document.querySelector('canvas')
const ui = new Worker('./worker.mjs', { type: 'module' })
const source = async file => {
  const response = await fetch(file)
  if (!response.ok) throw new Error(file)
  return response.text()
}
const program = await source("./app.txt")
const output = canvas.getContext('bitmaprenderer')
// While a narrower layout is shaping, keep the old pixels at their
// original scale and origin. Otherwise mobile browsers zoom the page out
// to fit the old surface, changing the viewport again during reflow.
canvas.style.maxWidth = '100%'
canvas.style.objectFit = 'cover'
canvas.style.objectPosition = 'left top'
// Keep a scrollbar gutter once it appears until the next viewport change.
// Otherwise a breakpoint could alternate between a short and a tall frame.
let viewportWidth, viewportHeight, available
function size() {
  if (viewportWidth !== innerWidth || viewportHeight !== innerHeight) {
    viewportWidth = innerWidth
    viewportHeight = innerHeight
    available = innerWidth
  }
  available = Math.min(available, document.documentElement.clientWidth || innerWidth)
  // The inline baseline gap can change when moving between displays.
  const inset = Math.max(0, document.body.offsetHeight - canvas.offsetHeight)
  return { width: available, height: Math.max(1, innerHeight - inset), scale: devicePixelRatio }
}
let targets = [], revision = 0
ui.onmessage = ({ data: { bitmap, width, height, reveal, error, targets:next, revision:id } }) => {
  if (error) console.warn(error)
  if (id !== revision) return bitmap?.close()
  if (next) targets = next
  // Swap the native pixels, logical extent and scroll position in one task.
  // An independently composited canvas could still show the previous page
  // when its scroll position changes.
  if (bitmap) {
    canvas.style.width = width + 'px'
    canvas.style.height = height + 'px'
    if (canvas.width !== bitmap.width) canvas.width = bitmap.width
    if (canvas.height !== bitmap.height) canvas.height = bitmap.height
    output.transferFromImageBitmap(bitmap)
  } else if (bitmap === null) output.transferFromImageBitmap(null)
  if (reveal) {
    const y = canvas.getBoundingClientRect().top + reveal.y
    if (y < 0 || y + reveal.height > innerHeight) scrollBy(0, y - (innerHeight - reveal.height) / 2)
  }
}
ui.postMessage({ type: "start", revision, program, ...size() })
const send = (type, fields) => {
  if (type === "apply" || ["r", "e"].includes(fields?.key)) revision++
  if (type === "click") fields.hit = targets.findLast(t => fields.x >= t.x && fields.x < t.x + t.w && fields.y >= t.y && fields.y < t.y + t.h)
  // Resize notifications can arrive a frame after raw keyboard input.
  if (type === 'click' || type === 'key') ui.postMessage({ type: "resize", revision, ...size() })
  ui.postMessage({ type, revision, ...fields })
}
canvas.onclick = e => send('click', { x: e.offsetX, y: e.offsetY })
addEventListener('blur', () => send('blur'))
document.addEventListener('visibilitychange', () => {
  if (document.hidden) send('blur')
})
addEventListener('resize', () => send('resize', size()))
// Chromium can change density without firing resize or a media query
// change. Only sample the ratio here. No layout reads or paints at rest.
let density = devicePixelRatio
requestAnimationFrame(function watchDensity() {
  if (density !== devicePixelRatio) {
    density = devicePixelRatio
    send('resize', size())
  }
  requestAnimationFrame(watchDensity)
})
// A native scrollbar can change the usable width without a window resize.
new ResizeObserver(() => send('resize', size())).observe(document.documentElement)
addEventListener('keydown', e => {
  if (e.altKey || e.ctrlKey || e.metaKey) return
  if (['Tab', 'Enter', ' ', 'Escape'].includes(e.key)) e.preventDefault()
  send('key', { key: e.key, shift: e.shiftKey, repeat: e.repeat })
})
addEventListener('paste', e => {
  const program = e.clipboardData.getData('text/plain')
  if (program) send('apply', { program })
})
