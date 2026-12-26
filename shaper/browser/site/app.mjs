// The browser lends one surface, the viewport and input. Only the worker
// knows which targets exist, how to address them or what is selected.
const canvas = document.querySelector('canvas')
const ui = new Worker('./worker.mjs', { type: 'module' })
const source = async file => {
  const response = await fetch(file)
  if (!response.ok) throw new Error(file)
  return response.text()
}
const [program, cursor] = await Promise.all([source(canvas.dataset.file), source('./focus.lua')])
// The browser may reserve a few pixels below an inline surface's baseline.
// Measure the unstyled host once before handing the surface to the worker.
const inset = Math.max(0, document.body.offsetHeight - canvas.offsetHeight)
const surface = canvas.transferControlToOffscreen()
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
  return { width: available, height: Math.max(1, innerHeight - inset) }
}
ui.onmessage = ({ data: { reveal, error } }) => {
  if (error) console.warn(error)
  if (reveal) {
    const y = canvas.getBoundingClientRect().top + reveal.y
    if (y < 0 || y + reveal.height > innerHeight) scrollBy(0, y - (innerHeight - reveal.height) / 2)
  }
}
ui.postMessage({ type: 'start', surface, program, cursor, layout: canvas.hasAttribute('data-layout'), ...size() }, [surface])
const send = (type, fields) => {
  // Resize notifications can arrive a frame after raw keyboard input.
  if (type === 'click' || type === 'key') ui.postMessage({ type: 'resize', ...size() })
  ui.postMessage({ type, ...fields })
}
canvas.onclick = e => send('click', { x: e.offsetX, y: e.offsetY })
addEventListener('blur', () => send('blur'))
document.addEventListener('visibilitychange', () => {
  if (document.hidden) send('blur')
})
addEventListener('resize', () => send('resize', size()))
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
