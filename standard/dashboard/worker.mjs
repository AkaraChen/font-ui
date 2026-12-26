import { load } from './modules.mjs'
import { flow } from './flow.mjs'
const canvas = new OffscreenCanvas(1, 1)
const ctx = canvas.getContext('2d')
const face = new FontFace('Standard', 'url(./Standard.ttf)').load()
const ready = face.then(font => self.fonts.add(font))
let app, state, view, frame, example, focus, keyboard, revision
let generation = 0
const send = data => postMessage({ ...data, revision })
function commit(next, proposed, viewport, key, show, reset = false) {
  const model = next.project(proposed)
  const changed = reset || model.route !== frame?.route
  const result = flow(ctx, model, viewport, !changed && show && key)
  // A queued click may cross several navigations, even a round trip.
  // Keep the capability only while the same target remains visible.
  for (const t of result.targets) {
    const old = !reset && frame?.targets.find(prev => prev.key === t.key)
    t.generation = old ? old.generation : ++generation
  }
  const target = result.targets.find(t => t.key === key)
  const bitmap = canvas.transferToImageBitmap()
  app = next
  view = viewport
  state = proposed
  frame = { ...result, route:model.route }
  focus = changed ? undefined : target?.key
  keyboard = !!(focus && show)
  const reveal = changed ? {y:0,height:1} : keyboard && {y:target.y,height:target.h}
  postMessage({ ...frame, focus, bitmap, reveal, revision }, [bitmap])
}
onmessage = async ({ data }) => {
  try {
    await ready
    revision = data.revision
    if (data.type === 'start') {
      example = data.program
      view = data
      const pending = load(data.loading)
      const result = flow(ctx, pending.project(pending.initial), view)
      const bitmap = canvas.transferToImageBitmap()
      postMessage({ ...result, bitmap, pending:true, revision }, [bitmap])
    }
    const k = data.key
    if (data.type === 'start' || data.type === 'apply' || k === 'e') {
      const next = load(data.program || example)
      return commit(next, next.initial, view, undefined, false, true)
    }
    if (!frame) return
    if (data.type === 'resize') {
      if (view.width === data.width && view.height === data.height && view.scale === data.scale) return
      return commit(app, state, data, focus, keyboard)
    }
    if (data.type === 'blur' || k === 'Escape') {
      if (focus) return commit(app, state, view)
      return
    }
    if (data.repeat) return
    if (k === 'r') return commit(app, app.initial, view, undefined, false, true)
    const {targets} = frame
    if (k === 'Tab' && targets.length) {
      let i = targets.findIndex(t => t.key === focus)
      if (i < 0 && data.shift) i = 0
      const next = targets[(i + (data.shift ? -1 : 1) + targets.length) % targets.length]
      return commit(app, state, view, next.key, true)
    }
    const click = data.type === 'click'
    if (!click && !['Enter', ' '].includes(k)) return
    const key = click ? data.hit?.key : focus
    if (!targets.some(t => t.key === key && (!click || t.generation === data.hit.generation))) {
      if (keyboard) commit(app, state, view)
      else focus = undefined
      return
    }
    commit(app, app.step(state, key), view, key, !click)
  } catch (e) {
    send({error:e.message})
  }
}
