import { load } from './modules.mjs'
import { flow } from './flow.mjs'
import { mount, node, useLatinTransport } from './port.mjs'

let example
let app, state, view, frame, focus, keyboard
let generation = 0,
  revision = 0
const emit = (detail) => dispatchEvent(new CustomEvent('presentation', { detail }))

// Before returning to the browser always restore the last valid string.
// The mount keeps its extent while the same node is borrowed by Range.
let content = ''
function restore() {
  if (node.data !== content) node.data = content
}

function present(result, info) {
  const { content: text, ...meta } = result
  content = text
  mount.style.width = meta.width + 'px'
  mount.style.height = meta.height + 'px'
  restore()
  const { reveal } = info
  if (reveal) {
    const y = mount.getBoundingClientRect().top + reveal.y
    if (y < 0 || y + reveal.height > innerHeight) scrollBy(0, y - (innerHeight - reveal.height) / 2)
  }
  emit({ ...meta, ...info, length: text.length })
}

function commit(next, proposed, viewport, key, show, reset = false) {
  const model = next.project(proposed)
  const changed = reset || model.route !== frame?.route
  const result = flow(model, viewport, !changed && show && key)
  // A queued click may cross several navigations, even a round trip.
  // Keep the capability only while the same target remains visible.
  for (const t of result.targets) {
    const old = !reset && frame?.targets.find((prev) => prev.key === t.key)
    t.generation = old ? old.generation : ++generation
  }
  const target = result.targets.find((t) => t.key === key)
  app = next
  view = viewport
  state = proposed
  frame = { ...result, route: model.route }
  focus = changed ? undefined : target?.key
  keyboard = !!(focus && show)
  const reveal = changed ? { y: 0, height: 1 } : keyboard && { y: target.y, height: target.h }
  present(frame, { focus, reveal, revision: current })
}

let current
async function process(data) {
  current = data.revision
  try {
    if (data.repeat) return
    const k = data.key
    if (data.type === 'apply' || k === 'e') {
      let last = 0
      const next = await load(data.program || example, async () => {
        if (performance.now() - last < 240) return
        restore()
        await new Promise((resolve) => setTimeout(resolve, 0))
        last = performance.now()
      })
      return commit(next, next.initial, view, undefined, false, true)
    }
    if (!frame) return
    if (data.type === 'resize') {
      if (view.width === data.width && view.height === data.height && view.density === data.density) return
      return commit(app, state, data, focus, keyboard)
    }
    if (data.type === 'blur' || k === 'Escape') {
      if (focus) return commit(app, state, view)
      return
    }
    if (k === 'r') return commit(app, app.initial, view, undefined, false, true)
    const { targets } = frame
    if (k === 'Tab' && targets.length) {
      let i = targets.findIndex((t) => t.key === focus)
      if (i < 0 && data.shift) i = 0
      const next = targets[(i + (data.shift ? -1 : 1) + targets.length) % targets.length]
      return commit(app, state, view, next.key, true)
    }
    const click = data.type === 'click'
    if (!click && !['Enter', ' '].includes(k)) return
    const key = click ? data.hit?.key : focus
    if (!targets.some((t) => t.key === key && (!click || t.generation === data.hit.generation))) {
      if (keyboard) commit(app, state, view)
      else focus = undefined
      return
    }
    commit(app, app.step(state, key), view, key, !click)
  } catch (e) {
    console.warn(e.message)
    restore()
    emit({ error: e.message, revision: current })
  } finally {
    restore()
  }
}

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
  // Pinch zoom changes the raster scale without changing CSS hit geometry.
  const density = devicePixelRatio * (window.visualViewport?.scale || 1)
  return { width: available, height: innerHeight, density }
}

// Bind coordinates at event time. Process the resulting capabilities in
// order, including events queued while a new program is still loading.
const queue = []
function enqueue(data) {
  queue.push(data)
  if (queue.length === 1)
    setTimeout(async () => {
      while (queue.length) {
        await process(queue[0])
        queue.shift()
      }
    }, 0)
}
let viewport
const send = (type, fields) => {
  if (type === 'resize' || type === 'click' || type === 'key') {
    const next = size()
    if (next.width !== viewport.width || next.height !== viewport.height || next.density !== viewport.density) {
      viewport = next
      enqueue({ type: 'resize', revision: ++revision, ...viewport })
    }
    if (type === 'resize') return
  }
  if (type === 'apply' || (!fields?.repeat && ['r', 'e'].includes(fields?.key))) revision++
  if (type === 'click') {
    fields.hit =
      view?.width === viewport.width &&
      view?.height === viewport.height &&
      frame?.targets.findLast(
        (t) => fields.x >= t.x && fields.x < t.x + t.w && fields.y >= t.y && fields.y < t.y + t.h
      )
  }
  enqueue({ type, revision, ...fields })
}
function listen() {
  mount.onclick = (e) => send('click', { x: e.offsetX, y: e.offsetY })
  addEventListener('blur', () => send('blur'))
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) send('blur')
  })
  addEventListener('resize', () => send('resize'))
  // Switch tile limits immediately. Refine band joins once a pinch settles.
  let settle
  window.visualViewport?.addEventListener('resize', () => {
    clearTimeout(settle)
    const dense = devicePixelRatio * visualViewport.scale > 3
    if (dense !== (viewport.density > 3)) send('resize')
    else settle = setTimeout(() => send('resize'), 120)
  })
  // Chromium can change density without firing resize or a media query
  // change. Only sample the ratio here. No layout reads or paints at rest.
  let density = devicePixelRatio
  requestAnimationFrame(function watchDensity() {
    if (density !== devicePixelRatio) {
      density = devicePixelRatio
      send('resize')
    }
    requestAnimationFrame(watchDensity)
  })
  // A native scrollbar can change the usable width without a window resize.
  new ResizeObserver(() => send('resize')).observe(document.documentElement)
  addEventListener('keydown', (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    if (['Tab', 'Enter', ' ', 'Escape'].includes(e.key)) e.preventDefault()
    send('key', { key: e.key, shift: e.shiftKey, repeat: e.repeat })
  })
  addEventListener('paste', (e) => {
    const program = e.clipboardData.getData('text/plain')
    if (program) send('apply', { program })
  })
}

// The very same node displays ordinary status text between layout batches.
// Never yield to the renderer with a raw wire input in the node.
export async function start(program, probe, status) {
  example = program
  current = revision
  const show = async message => {
    status(message)
    await new Promise(resolve => setTimeout(resolve, 0))
    mount.className = ''
  }
  await show('Checking font layout…')
  let slow = false
  function note(bytes) {
    if (bytes) slow = true
    const detail = bytes ? '\nReading record · ' + bytes + ' bytes' : ''
    return slow ? detail + '\n\nText layout is slow here. For faster interaction, open in Chrome or Firefox.' : ''
  }
  try {
    let test
    try {
      test = await load(probe)
    } catch (e) {
      if (!e.cause?.emptyPrefix) throw e
      useLatinTransport()
      test = await load(probe, async (_, __, bytes) => {
        if (bytes) await show('Checking font layout…' + note(bytes))
      })
    }
    flow(test.project(test.initial), size())
  } catch (e) {
    throw Error('Font layout check failed. ' + e.message + '\nTry a current Chrome or Firefox.')
  }
  let last = -Infinity
  const progress = async (done, total, bytes) => {
    if (done !== total && performance.now() - last < 150) return
    const action = done === total ? 'Laying out the page…' : 'Preparing the page…'
    await show(action + '\n' + done + ' / ' + total + ' modules complete' + note(bytes))
    last = performance.now()
  }
  try {
    const next = await load(program, progress)
    viewport = size()
    commit(next, next.initial, viewport, undefined, false, true)
  } catch (e) {
    throw Error('Source or layout failed. ' + e.message)
  }
  listen()
}
