import { load } from './modules.mjs'
import { flow, position } from './flow.mjs'
import { mount, node, readBudget, useLatinTransport } from './port.mjs'

let example, app, state, view, frame, focus, keyboard, regions
let generation = 0, revision = 0, current = 0, content = ''
const emit = detail => dispatchEvent(new CustomEvent('presentation', { detail }))
const delay = () => new Promise(resolve => setTimeout(resolve, 0))
const pageTop = () => window.visualViewport?.pageTop ?? scrollY
function restore() {
  if (node.data !== content) node.data = content
}

// Range temporarily borrows the only text node. Restore the last commit
// before yielding, including during source changes and failed attempts.
function scheduler(progress) {
  let deadline = performance.now() + (progress ? 100 : 65)
  return async () => {
    if (performance.now() < deadline) return
    if (progress) await progress()
    else {
      restore()
      mount.setAttribute('aria-busy', 'true')
      await delay()
    }
    deadline = performance.now() + 165
  }
}

// Compensate for asynchronous native scrolling between text commits.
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
    // Clip the animated raster to preserve fractional joins.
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
  const pause = scheduler(progress)
  const model = next.project(proposed)
  const changed = reset || model.route !== frame?.route
  const { content:text, regions:groups, ...result } = await flow(model, viewport, !changed && show && key, pause)
  // Revoke queued clicks when a key disappears, even on a round trip.
  for (const t of result.targets) {
    const old = !reset && frame?.targets.find(prev => prev.key === t.key)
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

async function process({type, key:k, hit, shift, revision, program, size}) {
  current = revision
  try {
    if (type === 'apply' || k === 'e' || k === 'r') {
      const next = k === 'r' ? app : await load(program || example, scheduler())
      return await commit(next, next.initial, view, { reset:true })
    }
    if (size) return await commit(app, state, size, { key:focus, show:keyboard, resized:true })
    const { targets } = frame
    if (k === 'Tab' && targets.length) {
      const i = targets.findIndex(t => t.key === focus)
      const n = targets.length
      const next = targets[((i < 0 && shift ? 0 : i) + (shift ? -1 : 1) + n) % n]
      return await commit(app, state, view, { key:next.key, show:true })
    }
    const click = type === 'click'
    if (click || k === 'Enter' || k === ' ') {
      const key = click ? hit?.key : focus
      if (targets.some(t => t.key === key && (!click || t.generation === hit.generation)))
        return await commit(app, app.step(state, key), view, { key, show:!click })
      if (!keyboard) focus = undefined
    } else if (type !== 'blur' && k !== 'Escape') return
    if (focus) await commit(app, state, view)
  } catch (e) {
    restore()
    emit({ error:e.message, revision })
  } finally {
    mount.removeAttribute('aria-busy')
    restore()
  }
}

// Keep the scrollbar gutter until the viewport changes to avoid oscillation.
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
// Snapshot coordinates at dispatch and serialize commits, including
// source replacement. No program can publish over a later one.
let viewport, pending = Promise.resolve()
function enqueue(event) {
  pending = pending.then(delay).then(() => process(event))
}
function send(type, fields) {
  if (type !== 'blur' && type !== 'apply') {
    const next = size()
    if (Object.keys(next).some(k => next[k] !== viewport[k])) {
      viewport = next
      enqueue({ size:next, revision:++revision })
    }
    if (type === 'resize') return
  }
  if (type === 'apply' || ['r', 'e'].includes(fields?.key)) revision++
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
  // A release over another control still generates a native click.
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
  const resize = () => send('resize')
  addEventListener('resize', resize)
  // Switch tile limits immediately. Refine band joins once a pinch settles.
  let settle
  window.visualViewport?.addEventListener('resize', () => {
    clearTimeout(settle)
    const dense = devicePixelRatio * visualViewport.scale > 3
    if (dense !== (viewport.density > 3)) resize()
    else settle = setTimeout(resize, 120)
  })
  // Density can change without a resize event in Chromium.
  let density = devicePixelRatio
  requestAnimationFrame(function watchDensity() {
    if (density !== devicePixelRatio) {
      density = devicePixelRatio
      resize()
    }
    requestAnimationFrame(watchDensity)
  })
  // A scrollbar can change width without resizing the window.
  new ResizeObserver(resize).observe(document.documentElement)
  addEventListener('keydown', (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    if (['Tab', 'Enter', ' ', 'Escape'].includes(e.key)) e.preventDefault()
    if (!e.repeat) send('key', { key:e.key, shift:e.shiftKey })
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
  const show = async message => {
    status(message)
    await delay()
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
