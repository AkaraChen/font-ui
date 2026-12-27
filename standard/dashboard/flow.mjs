import { layout, tuples } from './port.mjs'
import { compose, measureText } from './text.mjs'
import { prepare, plot } from './series.mjs'

const text = n => n.letters ? n.letters.join('')
  : n.children.map(c => c.label || text(c)).filter(Boolean).join(', ')

// A slot and its mounted children can have different responsive scopes.
// Feed the resolved width back when the parent grants a flexible slot.
export async function flow(model, view, focus, pause = () => {}) {
  const mount = prepare(model)
  function scope(n, available) {
    return layout(1, [view.width, available, n.minWidth, n.maxWidth, n.above, n.below,
      n.wide, n.px ?? n.pad, n.horizontal], 3)
  }
  // Slot references splice into the same queue. Only a box opens
  // a new scope. Preserve the resolved input for flexible remeasurement.
  function children(list, available, parent) {
    const queue = list.map(child => ({child, record:parent, level:0})).reverse()
    const result = []
    while (queue.length) {
      const {child, record, level} = queue.pop()
      if (level > 48) throw Error('Circular slot')
      for (const ref of mount(child, record, scope(child, available)[0]).reverse()) {
        if (ref.box) result.push(ref.box)
        else queue.push({...ref, level:level+1})
      }
    }
    return result
  }
  function box(source, available, depth = 0) {
    if (depth > 48) throw Error('Circular flow')
    const n = {...source}
    const [, basis, inner] = scope(n, available)
    n.px ??= n.pad
    n.py ??= n.pad
    n.flex ||= !!n.grow
    n.children = children(n.children, basis, n.record).map(c => box(c, inner, depth + 1))
    if (n.letters) measureText(n)
    const [natural] = layout(2, [n.wide, n.px, n.horizontal, n.gap, n.span, n.icon !== undefined,
      n.measured, n.children.length, ...n.children.map(c => c.natural)], 1)
    return { ...n, sourceNode:source, basis:available, natural }
  }

  async function place(n, x, w) {
    await pause()
    if (n.grow && w !== n.basis) Object.assign(n, box(n.sourceNode, w))
    Object.assign(n, { x, w, y:0 })
    const { children, horizontal, gap } = n
    const [columns, width, ...spans] = layout(3, [w, n.px, horizontal, gap, n.grid, children.length,
      ...children.flatMap(c => [c.natural, c.flex]),
      ...children.flatMap(c => [c.natural, c.flex, !!c.letters, c.wide])], 2 + 2 * children.length, 2048)
    for (const [i,c] of children.entries()) await place(c, spans[2*i], spans[2*i+1])
    let content = n.span ?? 0
    if (n.letters) {
      const lines = layout(6, [width, n.letters.length, n.measured, n.leading, n.baseline,
        ...n.letters.flatMap((c,i) => [c.charCodeAt(0), ...n.widths[i]])], 4, 1024)
      content = lines.at(-1)
      n.lines = tuples(lines.slice(0, -1), 3)
    }
    if (n.ticks) {
      for (const tick of n.ticks) measureText(tick)
      const anchors = layout(13, [width, n.axis, n.ticks.length, ...n.ticks.map(t => t.measured)], 32, 4096)
      for (const [k, left] of tuples(anchors, 2)) {
        const c = box(n.ticks[k], width)
        await place(c, left, c.natural)
        children.push(c)
      }
    }
    const minimum = n.viewport === 'sticky' ? view.visibleHeight ?? view.height : n.viewport && view.height
    const sizes = layout(4, [horizontal, columns, n.py, gap, n.high, minimum, content, n.icon !== undefined,
      children.length, ...children.map(c => c.h)], 2 + 2 * children.length)
    n.content = sizes.at(-2)
    n.h = sizes.at(-1)
    children.forEach((c,i) => { c.y = sizes[2*i]; c.h = sizes[2*i+1] })
  }

  const root = box(mount(model.root, null, scope(model.root, view.width)[0])[0].box, view.width)
  await place(root, 0, view.width)
  const width = view.width, height = Math.max(1, root.h)
  if (!(width > 0 && width <= 8184 && height <= 8184)) throw Error('Layout capacity')
  const output = compose(view.density)
  const targets = [], runs = [], regions = []
  async function visit(n, left, top) {
    await pause()
    const x = n.x + left, y = n.y + top
    const { w, h, key, children } = n
    const ring = key && key === focus ? root.swatch : 0
    const order = layout(24, [n.ink, n.shadow, n.outline, ring, n.icon !== undefined,
      !!key, !!n.layers, !!n.lines, children.length], 4+children.length)
    const aligned = layout(5, [n.horizontal, n.py, h, n.content, children.length,
      ...children.flatMap(c => [c.y, c.h, c.stretch, c.flex])], 3 * children.length)
    for (const i of order) {
      if (i === -1) output.paint(n, x, y, root.ink, ring)
      else if (i === -2) {
        const area = layout(19, [key.charCodeAt(0), left, top, n.x, n.y, w, h], 5)
        if (area.length) targets.push({ ...output.hit(...area), label:n.label || text(n) })
      } else if (i === -3) await plot(output, n, x, y, pause)
      else if (i === -4) {
        runs.push({ text:text(n), x, y, w, h })
        output.line(n, x, y)
      } else {
        const c = children[i]
        const [dy, size, limit] = aligned.slice(i*3, i*3+3)
        c.y = dy
        c.h = size
        if (c.viewport === 'sticky') {
          const first = targets.length, line = runs.length
          const range = await output.record(() => visit(c, x, y))
          regions.push({ range, y: y + c.y, height: c.h, limit, offset: 0,
            items: [...targets.slice(first), ...runs.slice(line)] })
        } else await visit(c, x, y)
      }
    }
  }
  await visit(root, 0, 0)
  return { width, height, targets, runs, regions, content:output.finish() }
}

// An oversized group scrolls normally until its trailing edge is visible.
// Beyond that point it follows the viewport, stopping at its parent's end.
export function position(regions, top, height, replace) {
  let shift = 0, changed = false
  for (const region of regions) {
    const { range, y, limit, offset } = region
    range.start += shift
    const dy = Math.max(0, Math.min(limit, top - y - Math.max(0, region.height - height)))
    if (dy === offset) continue
    const text = range.at(dy)
    replace(range.start, range.length, text)
    shift += text.length - range.length
    range.length = text.length
    for (const item of region.items) item.y += dy - offset
    region.offset = dy
    changed = true
  }
  return changed
}
