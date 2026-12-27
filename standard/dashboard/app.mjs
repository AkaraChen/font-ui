import { load } from './modules.mjs'
import { flow, position } from './flow.mjs'
import { mount, node, readBudget, useLatinTransport } from './port.mjs'

let example
let app, state, view, frame, focus, keyboard, regions
let generation = 0,
  revision = 0
const emit = (detail) => dispatchEvent(new CustomEvent('presentation', { detail }))

// Before returning to the browser always restore the last valid string.
// The mount keeps its extent while the same node is borrowed by Range.
let content = ''
function restore() {
  if (node.data !== content) node.data = content
}

// Native scrolling can composite an old text run at a newer scroll offset
// before the scroll event. Cancel just that difference across the whole
// node. The timeline contributes +liveY, the last text commit -sampledY.
// They sum to zero at every matching frame. Neither knows any control.
const pageTop = () => window.visualViewport?.pageTop ?? scrollY
let compensation, extent = 0, sampledY = 0
function syncScroll() {
  const distance = regions.length ? Math.max(0, frame.height - innerHeight) : 0
  if (distance === extent || typeof ScrollTimeline !== 'function') return
  compensation?.cancel()
  extent = distance
  compensation = undefined
  mount.style.translate = ''
  mount.style.clipPath = ''
  if (extent) {
    compensation = mount.animate(
      [{ transform: 'translateY(0)' }, { transform: 'translateY(' + extent + 'px)' }],
      { timeline: new ScrollTimeline({ source: document.documentElement }), fill: 'both' }
    )
  }
}

function reposition() {
  if (!regions.length) return false
  if (compensation) {
    sampledY = scrollY
    mount.style.translate = '0 ' + -sampledY + 'px'
    // Keep the animated raster within the viewport. Oversized surfaces
    // can be downsampled and filtered across fractional glyph joins.
    mount.style.clipPath = 'inset(' + sampledY + 'px 0 ' + (extent - sampledY) + 'px 0)'
  }
  const top = Math.round(pageTop() * 4) / 4
  const moved = position(regions, top, view.visibleHeight, (start, length, text) => {
    node.replaceData(start, length, text)
  })
  if (moved) content = node.data
  return moved
}

function report(info) {
  emit({ ...frame, focus, revision: current, length: content.length, ...info })
}

function onScroll() {
  if (reposition()) report({ repositioned: true })
}

async function commit(next, proposed, viewport, { key, show, reset, resized, progress } = {}) {
  let last = performance.now()
  async function pause() {
    if (performance.now() - last < 260) return
    if (progress) await progress()
    else {
      restore()
      mount.setAttribute('aria-busy', 'true')
      await new Promise(resolve => setTimeout(resolve, 0))
    }
    last = performance.now()
  }
  const model = next.project(proposed)
  const changed = reset || model.route !== frame?.route
  const { content: text, regions: groups, ...result } = await flow(model, viewport, !changed && show && key, pause)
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
  regions = groups
  focus = changed ? undefined : target?.key
  keyboard = !!(focus && show)
  content = text
  mount.style.width = frame.width + 'px'
  mount.style.height = frame.height + 'px'
  restore()
  syncScroll()
  if (changed) scrollTo(0, 0)
  const reveal = keyboard && !resized && { y: target.y, height: target.h }
  reposition()
  if (reveal && (target.y < pageTop() || target.y + target.h > pageTop() + view.visibleHeight)) {
    scrollTo(0, reveal.y - (view.visibleHeight - target.h) / 2)
    reposition()
  }
  report({ reveal })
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
      return await commit(next, next.initial, view, { reset: true })
    }
    if (!frame) return
    if (data.type === 'resize') {
      if (sameSize(view, data)) return
      return await commit(app, state, data, { key: focus, show: keyboard, resized: true })
    }
    if (data.type === 'blur' || k === 'Escape') {
      if (focus) return await commit(app, state, view)
      return
    }
    if (k === 'r') return await commit(app, app.initial, view, { reset: true })
    const { targets } = frame
    if (k === 'Tab' && targets.length) {
      let i = targets.findIndex((t) => t.key === focus)
      if (i < 0 && data.shift) i = 0
      const next = targets[(i + (data.shift ? -1 : 1) + targets.length) % targets.length]
      return await commit(app, state, view, { key: next.key, show: true })
    }
    const click = data.type === 'click'
    if (!click && !['Enter', ' '].includes(k)) return
    const key = click ? data.hit?.key : focus
    if (!targets.some((t) => t.key === key && (!click || t.generation === data.hit.generation))) {
      if (keyboard) await commit(app, state, view)
      else focus = undefined
      return
    }
    await commit(app, app.step(state, key), view, { key, show: !click })
  } catch (e) {
    console.warn(e.message)
    restore()
    emit({ error: e.message, revision: current })
  } finally {
    mount.removeAttribute('aria-busy')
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
  // Keep the layout width on pinch, but fit sticky groups to the visible height.
  const density = devicePixelRatio * (window.visualViewport?.scale || 1)
  const visibleHeight = Math.round(window.visualViewport?.height || innerHeight)
  return { width: available, height: innerHeight, visibleHeight, density }
}
function sameSize(a, b) {
  return a.width === b.width && a.height === b.height && a.density === b.density && a.visibleHeight === b.visibleHeight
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
    if (!sameSize(next, viewport)) {
      viewport = next
      enqueue({ type: 'resize', revision: ++revision, ...viewport })
    }
    if (type === 'resize') return
  }
  if (type === 'apply' || (!fields?.repeat && ['r', 'e'].includes(fields?.key))) revision++
  enqueue({ type, revision, ...fields })
}
function contains(t, x, y) {
  return x >= t.x && x < t.x + t.w && y >= t.y && y < t.y + t.h
}
function hit(e) {
  if (view.width !== viewport.width || view.height !== viewport.height) return
  const left = scrollX, top = compensation ? sampledY : scrollY
  const t = frame.targets.findLast(t => contains(t, e.clientX + left, e.clientY + top))
  // Freeze the displayed client bounds. Scrolling mutates the live targets.
  return t && { ...t, x: t.x - left, y: t.y - top }
}
function listen() {
  // All controls share one native element. Releasing outside a virtual
  // control still produces a click, even over a different control.
  let press
  mount.onpointerdown = e => { press = { id: e.pointerId, hit: hit(e) } }
  mount.onpointerup = e => {
    if (press?.id === e.pointerId && press.hit && !contains(press.hit, e.clientX, e.clientY))
      press.cancelled = true
  }
  mount.onpointercancel = e => {
    if (press?.id === e.pointerId) press.cancelled = true
  }
  mount.onclick = (e) => {
    const down = press
    press = undefined
    if (down?.cancelled) return
    send('click', { hit: down && down.id === e.pointerId ? down.hit : hit(e) })
  }
  addEventListener('scroll', onScroll)
  window.visualViewport?.addEventListener('scroll', onScroll)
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
    readBudget()
    await flow(test.project(test.initial), size())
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
    let batch = 0
    await commit(next, next.initial, viewport, { reset: true,
      progress: () => show('Laying out the page…\nBatch ' + ++batch) })
  } catch (e) {
    throw Error('Source or layout failed. ' + e.message)
  }
  listen()
}
