import { load, schedulerLibrary } from './modules.mjs'
import { flow, position } from './flow.mjs'
import { compose, useLines, printLines, gutter } from './text.mjs'
import { mount, node, displayRun, readBudget, useLatinTransport } from './port.mjs'

let example, app, state, view, frame, focus, keyboard, regions, mark
let generation = 0, revision = 0, current = 0, content = ''
const emit = detail => dispatchEvent(new CustomEvent('presentation', { detail }))
const delay = () => new Promise(resolve => setTimeout(resolve))
function paintTurn(frames = 1) {
  return new Promise(resolve => {
    const timer = setTimeout(resolve, document.hidden ? 0 : 100)
    requestAnimationFrame(function tick() {
      if (--frames > 0) return requestAnimationFrame(tick)
      clearTimeout(timer)
      setTimeout(resolve)
    })
  })
}
const pixelRatio = () => devicePixelRatio * (window.visualViewport?.scale || 1)
const pageTop = () => window.visualViewport?.pageTop ?? scrollY
let printed, buffer
function restore() {
  if (Array.isArray(content)) {
    if (printed !== content) {
      buffer = printLines(content, frame.height)
      printed = content
    }
    mount.style.textIndent = -buffer.indent + 'px each-line'
    if (node.data !== buffer.text) node.data = buffer.text
  } else displayRun(content)
}

// Range temporarily borrows the only text node. Restore the last commit
// before yielding, including during source changes and failed attempts.
function scheduler(progress, key) {
  let deadline = performance.now() + (progress ? 100 : 125)
  return async (immediate = false) => {
    if (immediate !== true && performance.now() < deadline) return
    if (progress) await progress()
    else {
      if (!mount.hasAttribute('aria-busy')) {
        restore()
        mount.setAttribute('aria-busy', 'true')
        await Promise.resolve()
        const t = frame.targets.find(t => t.key === key)
        if (t && frame.swatch) {
          const output = compose(view.density)
          const range = await output.record(() => output.paint(t, t.x, t.y, 0, -frame.swatch))
          mark = { range, t, y:t.y }
          content = content.concat(range.at(0))
          restore()
          report({ repositioned:true, feedback:key })
        }
      } else restore()
      await paintTurn(immediate === true ? 2 : 1)
    }
    deadline = performance.now() + (progress ? 190 : 140)
  }
}

// Keep the entire run at its sampled offset until both the sticky
// range and the body can move together. Native scroll owns the extent.
let sampledY = 0
function syncScroll() {
  document.body.style.height = regions.length || Array.isArray(content) ? frame.height + 'px' : ''
  mount.style.position = regions.length ? 'fixed' : ''
  mount.style.translate = ''
  mount.style.clipPath = ''
}

function reposition() {
  if (!regions.length) return false
  sampledY = scrollY
  mount.style.translate = '0 ' + -sampledY + 'px'
  const below = frame.height - innerHeight - sampledY
  const pad = Array.isArray(content) ? gutter : 0
  mount.style.clipPath = 'inset(' + (sampledY + pad) + 'px 0 ' + (Math.max(0, below) + pad) + 'px 0)'
  function replace(start, length, text) {
    if (Array.isArray(content)) {
      content = content.slice(0,start).concat(text, content.slice(start+length))
    } else node.replaceData(start, length, text)
  }
  const top = Math.round(pageTop() * 4) / 4
  const moved = position(regions, top, view.visibleHeight, replace)
  if (moved) {
    if (mark) {
      const {range,t,y} = mark
      const part = range.at(t.y-y)
      const end = Array.isArray(content) ? content.length : node.length
      replace(end-range.length, range.length, part)
      range.length = part.length
    }
    if (Array.isArray(content)) restore()
    else content = node.data
  }
  return moved
}

function report(info) {
  emit({ ...frame, focus, revision: current, length: node.length, ...info })
}

function onScroll() {
  if (reposition()) report({ repositioned: true })
}

async function commit(next, proposed, viewport, { key, show, reset, resized, progress } = {}) {
  const pause = scheduler(progress, resized ? undefined : key)
  if (typeof proposed === 'function') {
    // A cold handler can occupy a whole shaping run. Give the pressed
    // target one native paint opportunity before entering that run.
    if (frame.swatch) await pause(true)
    proposed = proposed()
  }
  const model = next.project(proposed, pause)
  const changed = reset || model.route !== frame?.route
  const { content:text, regions:groups, ...result } = await flow(model, viewport, !changed && show ? key : undefined, pause)
  // Revoke queued clicks when a key disappears, even on a round trip.
  for (const t of result.targets) {
    const old = !reset && frame?.targets.find(prev => prev.key === t.key)
    t.generation = old ? old.generation : ++generation
  }
  const target = result.targets.find((t) => t.key === key)
  // Validate the alternate position stream before publishing any state.
  const lined = Array.isArray(text)
  if (lined) {
    buffer = printLines(text, result.height)
    printed = text
  }
  app = next
  view = viewport
  state = proposed
  frame = { ...result, route: model.route }
  regions = groups
  focus = changed ? undefined : target?.key
  keyboard = !!(focus && show)
  mark = undefined
  content = text
  mount.style.width = frame.width + 'px'
  mount.classList.toggle('lines', lined)
  mount.style.height = (frame.height + (lined ? 2*gutter : 0)) + 'px'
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
      const next = k === 'r' ? app : await load(program || example, scheduler(), app)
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
        return await commit(app, () => app.step(state, key), view, { key, show:!click })
      if (click && hit) return // A revoked press cannot clear the new frame's focus.
      if (!keyboard) focus = undefined
    } else if (type !== 'blur' && k !== 'Escape') return
    if (focus) await commit(app, state, view)
  } catch (e) {
    // Keep the last frame interactive. Retry the latest failed size on
    // real input, without looping on resize observers or density changes.
    if (size && size === viewport) retryResize = true
    if (mark) {
      content = content.slice(0, content.length-mark.range.length)
      mark = undefined
      restore()
      report({ repositioned:true })
    }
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
  const visibleHeight = Math.round(window.visualViewport?.height || innerHeight)
  return { width: available, height: innerHeight, visibleHeight, density:pixelRatio() }
}
// Snapshot coordinates at dispatch and serialize commits, including
// source replacement. No program can publish over a later one.
let viewport, tail, retryResize = false, pending = Promise.resolve()
function enqueue(event) {
  // Coalesce only adjacent, unstarted resizes. Input freezes its viewport.
  if (event.size && tail?.size) return Object.assign(tail, event)
  tail = event
  pending = pending.then(delay).then(async () => {
    if (tail === event) tail = undefined
    await process(event)
    // Let the committed result survive a full rendering interval before
    // the next press borrows this same Text, even if it arrives after
    // process() returns. Cached steps can finish in a single frame.
    if (tail || event.type === 'click') await paintTurn(2)
  })
}
function send(type, fields) {
  // A paste can arrive from the very same resize event. Settle that
  // viewport before replacing the program, even if the new source fails.
  if (type !== 'blur') {
    const next = size()
    if ((retryResize && type !== 'resize') || Object.keys(next).some(k => next[k] !== viewport[k])) {
      retryResize = false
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
  // The pending viewport has no hit map yet. Capture the target the
  // user can see, then check its generation when the queue reaches it.
  const left = scrollX, top = regions.length ? sampledY : scrollY
  const t = frame.targets.findLast(t => contains(t, e.clientX + left, e.clientY + top))
  // Freeze the displayed client bounds. Scrolling mutates the live targets.
  return t && { key:t.key, generation:t.generation, x:t.x-left, y:t.y-top, w:t.w, h:t.h }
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
    if (down && e.pointerId != null && down.id !== e.pointerId) return
    press = undefined
    if (down?.cancelled) return
    // Even an empty press remains empty if layout moves a button under it.
    send('click', { hit: down ? down.hit : hit(e) })
  }
  addEventListener('scroll', onScroll)
  window.visualViewport?.addEventListener('scroll', onScroll)
  addEventListener('blur', () => send('blur'))
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) send('blur')
  })
  // A capture or rotation can expose a transient backing viewport.
  // Read once across two animation frames. Real input samples size itself.
  let measuring = false
  function resize() {
    if (measuring) return
    measuring = true
    requestAnimationFrame(() => requestAnimationFrame(() => {
      measuring = false
      send('resize')
    }))
  }
  addEventListener('resize', resize)
  // The font chooses the tile limit. Sample pinch and device scale
  // together, including changes with no window resize event.
  window.visualViewport?.addEventListener('resize', resize)
  requestAnimationFrame(function watchDensity() {
    if (pixelRatio() !== viewport.density) resize()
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
export async function start(program, probe, status, face, library) {
  schedulerLibrary(library)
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
      useLines(face)
      test = await load(probe, async (_, __, bytes) => {
        if (bytes) await show('Checking font layout…' + note(bytes))
      })
    }
    readBudget()
    // The probe runs the same Lua scheduler as a real page. A slow
    // shaper can spend minutes here before reading the first module.
    let batch = 0
    const pause = scheduler(() => show('Checking font layout…\nBatch ' + ++batch + note()))
    await flow(test.project(test.initial, pause), size(), undefined, pause)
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
