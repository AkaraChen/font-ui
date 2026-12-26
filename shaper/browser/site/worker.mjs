// One coordinator per surface. Positioning, focus and event replay work
// unchanged whether the caller keeps the surface or receives each frame.
import { hit, position, write } from './text.mjs'

let surface, ctx, shaper, face, cursor, frame
let transfer, dirty = false, scale = 1
let view, example, layout, program, focus, error
let tape = '', busy = false, keyboard = false, display = true, disable = false
// Actions belong to the visible program. Commands survive a failed action
// and close that program's hit targets until the command queue drains.
let actions = []
const commands = []

function shape(input) {
  shaper ??= new Worker('./shaper.mjs', { type: 'module' })
  return new Promise((resolve, reject) => {
    const fail = () => {
      clearTimeout(timer)
      shaper.terminate()
      shaper = null
      reject(new Error('Shaper stopped'))
    }
    const timer = setTimeout(fail, 15000)
    shaper.onerror = fail
    shaper.onmessage = ({ data }) => {
      clearTimeout(timer)
      if (data.error) fail()
      else resolve(data)
    }
    shaper.postMessage({ input, disable })
  })
}

async function load(input, width) {
  const { result, display: bytes } = await shape(input)
  if (bytes) {
    if (face) self.fonts.delete(face)
    try {
      face = await new FontFace('ShapedUI', bytes).load()
      self.fonts.add(face)
    } catch (reason) {
      // The buffer was transferred only once. A retry needs a fresh shaper.
      shaper.terminate()
      shaper = null
      throw reason
    }
  }
  if (!result) throw new Error(disable ? 'Wasm disabled' : 'Shaping failed')
  return position(result, width)
}

function targets() {
  return display && !commands.length && frame ? frame.boxes : []
}

function selected() {
  return targets().find(b => b.key === focus)
}

function paint() {
  dirty = true
  if (!frame) {
    ctx.clearRect(0, 0, surface.width, surface.height)
    return
  }
  // Match the nearest device pixel at the edges of the logical surface.
  const w = Math.max(1, Math.round(frame.width * scale))
  const h = Math.max(1, Math.round(frame.height * scale))
  if (surface.width !== w) surface.width = w
  if (surface.height !== h) surface.height = h
  ctx.setTransform(scale, 0, 0, scale, 0, 0)
  ctx.clearRect(0, 0, frame.width, frame.height)
  write(ctx, frame, display)
  const box = selected()
  if (keyboard && box && cursor) {
    write(ctx, cursor, display, box.x + (box.width - cursor.width) / 2, box.y + box.height - cursor.height)
  }
}

function report(extra) {
  const state = { tape, busy, focus, error, display, disable, boxes: targets(), ...extra }
  if (transfer && dirty) {
    dirty = false
    const bitmap = frame ? surface.transferToImageBitmap() : null
    self.postMessage({ ...state, bitmap, width: frame?.width, height: frame?.height }, bitmap ? [bitmap] : [])
  } else self.postMessage(state)
}

// Only commit a successful frame. Queue resolved addresses, never coordinates
// from an old viewport or a speculative history based on uncommitted input.
async function run(text, events, replace = false) {
  let revealTop = replace
  busy = true
  error = ''
  if (replace) {
    frame = focus = undefined
    keyboard = false
    paint()
  }
  report()
  try {
    if (!cursor) cursor = await load(view.cursor + '\n--@24x1:', 24)
    for (;;) {
      const current = view
      const suffix = layout ? '--@' + current.width + 'x' + current.height + ':' : '--'
      const input = text + (text.endsWith('\n') ? '' : '\n') + suffix + events
      const next = await load(input, current.width)
      // Retire queued presses as soon as their targets disappear, even if a
      // later queued navigation would bring the same keys back into view.
      const visible = key => next.boxes.some(b => b.key === key)
      if (actions.length) actions = actions.filter(visible)
      // Keep the visible frame and its coordinates through a burst or a
      // stale resize. Only the last result is presented with its reveal.
      if (current === view && !actions.length) {
        if (frame && frame.transitions !== next.transitions) revealTop = true
        frame = next
        frame.view = current
        if (!selected()) focus = undefined
        if (!commands.length) paint()
      } else if (frame && frame.transitions !== next.transitions) {
        // Until the new layout arrives, only shared controls can still
        // be hit at their old coordinates.
        frame.boxes = frame.boxes.filter(b => visible(b.key))
        if (!selected()) focus = undefined
      }
      program = text
      tape = events
      if (!actions.length && current === view) break
      events = tape + (actions.shift() ?? '')
    }
  } catch (reason) {
    error = reason.message
    frame = focus = undefined
    actions.length = 0
    paint()
  } finally {
    busy = false
    drain(revealTop)
  }
}

function input(event) {
  const boxes = targets()
  if (!boxes.length) return
  if (event.type === 'blur' || event.key === 'Escape') {
    focus = undefined
    if (keyboard) paint()
    keyboard = false
    return report()
  }
  if (event.type === 'click') {
    focus = hit(boxes, event.x, event.y)?.key
    if (keyboard) {
      keyboard = false
      paint()
    }
  } else if (event.key === 'Tab') {
    const at = boxes.findIndex(b => b.key === focus)
    const index = event.shift ? (at <= 0 ? boxes.length - 1 : at - 1) : (at + 1) % boxes.length
    focus = boxes[index].key
    keyboard = true
    paint()
    return report({ reveal: selected() })
  } else if (!event.repeat && (event.key === 'Enter' || event.key === ' ')) {
    keyboard = true
  } else return
  if (!focus) return report()
  report({ action: focus, event })
  if (busy) actions.push(focus)
  else run(program, tape + focus)
}

// Serialize commands on the same shaper. Resolve program and tape only when
// the previous operation has committed or rolled back. Don't publish an idle
// state between commands, even when toggling the display needs no shaping.
function drain(revealTop = false) {
  while (commands.length) {
    const data = commands.shift()
    if (data.type === 'display' && face && !disable) {
      display = !display
      if (display) self.fonts.add(face)
      else self.fonts.delete(face)
      paint()
      if (display && frame && frame.view !== view) return run(program, tape)
      continue
    }
    if (!display) continue
    if (data.type === 'wasm') {
      disable = !disable
      return run(program, tape, true)
    }
    if (disable) continue
    if (data.type === 'apply') return run(data.program, '', true)
    if (data.type === 'example') return run(example, '', true)
    if (data.type === 'restore') return run(program, tape, true)
    if (data.type === 'reset') return run(program, '', true)
  }
  report({ reveal: (keyboard && selected()) || (revealTop && { y: 0, height: 1 }) })
}

self.onmessage = ({ data }) => {
  if (data.type === 'start' && !view) {
    transfer = !data.surface
    surface = data.surface ?? new OffscreenCanvas(1, 1)
    ctx = surface.getContext('2d')
    example = program = data.program
    layout = data.layout
    scale = data.scale || 1
    view = { width: data.width, height: data.height, cursor: data.cursor }
    return run(example, '')
  }
  if (!view) return
  if (data.type === 'resize') {
    if (!data.width || !data.height) return
    const previous = scale
    scale = data.scale || scale
    if (view.width === data.width && view.height === data.height) {
      // Density alone changes neither shaping nor the active hit targets.
      if (previous !== scale && frame && !busy) {
        paint()
        report()
      }
      return
    }
    view = { ...view, width: data.width, height: data.height }
    if (!busy && !error && display) run(program, tape)
    return
  }
  if (data.type === 'key' && !data.repeat) {
    const command = { f: 'display', w: 'wasm', r: 'reset', z: 'restore', e: 'example' }[data.key]
    if (command) data.type = command
  }
  if (['click', 'key', 'blur'].includes(data.type)) return input(data)
  if (!['display', 'wasm', 'apply', 'example', 'restore', 'reset'].includes(data.type)) return
  commands.push(data)
  focus = undefined
  keyboard = false
  if (busy) report()
  else drain()
}
