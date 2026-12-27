import { layout, tuples } from './port.mjs'
import { compose, measureText, typeset } from './text.mjs'
import { prepare, plot } from './series.mjs'

const text = n => n.letters ?? n.children.map(c => c.label || text(c)).filter(Boolean).join(', ')

// A slot and its mounted children can have different responsive scopes.
// Feed the resolved width back when the parent grants a flexible slot.
export async function flow(model, view, focus, pause = () => {}) {
  const mount = prepare(model, view, pause)
  const { fragments, reads, values } = model
  function scope(n, width, demand) {
    return layout(1, [view.width, width, n.minWidth, n.maxWidth, n.above, n.below,
      n.wide, n.px ?? n.pad, n.horizontal, demand, n.grow], 4)
  }
  // A candidate can be hidden at the exact width of its assigned track.
  // Probe the whole plan before opening subtrees. Each repeat removes at
  // least one source, then asks the same Lua view to plan the survivors.
  async function fitTracks(group, width, demand) {
    let items = await model.get(group.item)
    for (;;) {
      const count = +group.grid
      if (!Number.isInteger(count) || count < 1 || count > 128) throw Error('Invalid track count')
      const [, basis] = scope(group, width, demand)
      // Lua supplies the normalized left and right edge of each lane.
      // Keep fractional-pixel rounding on the same native ruler as grids.
      const units = +(group.cap ?? count)
      if (!Number.isInteger(units) || units < 1 || units > 128) throw Error('Invalid track resolution')
      const ruler = layout(3, [basis, group.px ?? group.pad, 0, group.gap, units, units, ...Array(8*units).fill(0)],
        2 + 3*units, 2048)
      const edges = tuples(ruler.slice(2), 3)
      const lanes = group.children.map(ref => {
        const index = +ref.column - 1, lane = +ref.inset
        const first = edges[+(ref.shift ?? lane)-1], last = edges[+(ref.high ?? lane)-1]
        if (!items[index] || !Number.isInteger(lane) || lane < 1 || lane > count ||
            !first || !last || first[0] > last[0] || first[2] < 0 || last[2] < 0)
          throw Error('Invalid track')
        return [lane, first[1], last[1]+last[2]-first[1]]
      })
      const hidden = new Set(), children = [], tracks = []
      for (const ref of group.children) {
        const index = +ref.column - 1, slot = items[index]
        // A hidden item consumes no lane. Fixed plans use the declared
        // lane sequence too, even when they have no measurement binding.
        const [,x,w] = lanes[children.length]
        const child = await mount(slot, group.record, scope(slot, w)[0], w)
        if (child === undefined || Array.isArray(child)) throw Error('Expected one track child')
        if (child === null) hidden.add(index)
        else {
          tracks.push([children.length, x, w])
          children.push(child)
        }
      }
      if (!hidden.size || !group.binding) return { ...group, children, tracks }
      items = items.filter((_, i) => !hidden.has(i))
      const port = group.item
      group = await mount(group.binding, group.record, true, width, { port, items })
      if (group?.active !== 'tracks' || group.item !== port) throw Error('Invalid track binding')
    }
  }
  // An offered width and a demand for an intrinsic measurement are
  // separate. The font may defer a subtree until its final allocation.
  async function open(source, width, demand = -1, depth = 0, fresh = false) {
    await pause()
    if (depth > 48) throw Error('Circular flow')
    const { template, record } = source
    const saved = template && fragments.get(record || template)
    if (!fresh && saved && saved.template === template && saved.record === record &&
        saved.view === view && saved.width === width && saved.demand === demand && saved.depth === depth &&
        saved.deps.every(([k,v]) => values.get(k) === v)) {
      for (const [k] of saved.deps) reads.push(k)
      return { ...saved.box, saved }
    }
    const start = reads.length
    const fitted = source.active === 'tracks' && scope(source, width, demand)[3] >= 0
      ? await fitTracks(source, width, demand) : source
    const n = { ...fitted, sourceNode:source, basis:width }
    const [, basis, inner, request] = scope(n, width, demand)
    n.px ??= n.pad
    n.py ??= n.pad
    n.flex ||= !!n.grow
    if (request < 0) return { ...n, basis:-1 }
    const entries = []
    async function expand(c, parent, level) {
      if (level > 48) throw Error('Circular slot')
      const ref = await mount(c, parent, scope(c, basis)[0], inner)
      if (Array.isArray(ref)) {
        for (const child of ref) await expand(child, c.record || parent, level + 1)
      } else if (ref) entries.push(await open(ref, inner, request, depth + 1))
    }
    if (n.tracks) {
      for (const [i,,w] of n.tracks)
        entries.push(await open(n.children[i], w, request, depth + 1))
    } else for (const c of n.children) await expand(c, n.record, 0)
    n.children = entries
    if (n.letters !== undefined) measureText(n)
    n.natural = n.wide
    if (request === 2) {
      const widths = n.children.map(c => c.natural)
      ;[n.natural] = layout(2, [n.wide, n.px, n.horizontal, n.gap, n.span, n.icon !== undefined,
        n.measured, widths.length, ...widths], 1)
    }
    if (template) n.entry = { template, record, view, width, demand, depth, keys:reads.slice(start) }
    return n
  }

  async function place(n, x, w) {
    await pause()
    // The parent can grant a different width even at a fixed viewport.
    // Re-open the immutable source rather than mutating placed children.
    if (n.saved) {
      if (w === n.w) return Object.assign(n, {x})
      const {width, demand, depth} = n.saved
      n = await open(n.sourceNode, width, demand, depth, true)
    }
    const start = reads.length
    Object.assign(n, { x, w, y:0 })
    if (n.letters !== undefined) {
      await typeset(n, model.line, pause)
      return n
    }
    const { children, horizontal, gap } = n
    // A placed group already carries every child rectangle in local
    // coordinates. Its hit box still follows the same font path.
    if (n.active === 'place') {
      n.content = n.h = +n.high
      n.sizes = []
      for (const c of children) {
        const rect = [+c.inset, +c.shift, +c.wide, +c.high]
        if (!rect.every(Number.isSafeInteger) || rect[2] < 0 || rect[3] < 0)
          throw Error('Invalid placement')
        await place(c, rect[0], rect[2])
        n.sizes.push(rect[1], rect[3])
      }
      return n
    }
    const [columns, width, ...jobs] = n.tracks ? [+n.grid, w] : layout(3, [w, n.px, horizontal, gap, n.grid, children.length,
      ...children.flatMap(c => [c.natural, c.flex]),
      ...children.flatMap(c => [c.natural, c.flex, c.letters !== undefined, c.wide, c.grow, c.grow && c.basis])],
      2 + 3 * children.length, 2048)
    for (const [ref,left,size] of n.tracks ?? tuples(jobs, 3)) {
      const i = ref < 0 ? ~ref : ref
      if (ref < 0) children[i] = await open(children[i].sourceNode, size)
      children[i] = await place(children[i], left, size)
    }
    if (n.ticks) {
      const sizes = n.ticks.map(measureText)
      const anchors = layout(13, [width, n.axis, sizes.length, ...sizes], 32, 4096)
      for (const [k, left] of tuples(anchors, 2)) {
        const c = n.ticks[k]
        await place(c, left, c.measured)
        children.push(c)
      }
    }
    const sizes = layout(4, [horizontal, columns, n.py, gap, n.high, n.span, n.icon !== undefined,
      children.length, view.height, view.visibleHeight ?? view.height, n.viewport?.charCodeAt(0),
      ...children.map(c => c.h)], 3 + 2 * children.length)
    ;[n.content, n.h, n.sticky] = sizes.slice(-3)
    n.sizes = sizes
    if (n.entry) {
      const entry = n.entry
      entry.deps = Array.from(new Set(entry.keys.concat(reads.slice(start))), k => [k,values.get(k)])
      entry.box = { ...n }
      fragments.set(n.record || n.template, entry)
    }
    return n
  }

  const source = await mount(model.root, null, scope(model.root, view.width)[0])
  if (!source || Array.isArray(source)) throw Error('Expected one visible root')
  const root = await open(source, view.width)
  await place(root, 0, view.width)
  const width = view.width, height = Math.max(1, root.h)
  if (!(width > 0 && width <= 8184 && height <= 8184)) throw Error('Layout capacity')
  const output = compose(view.density)
  const targets = [], runs = [], regions = []
  async function visit(n, left, top) {
    await pause()
    const x = n.x + left, y = n.y + top
    const entry = !output.recording && n.entry
    const part = entry && entry.part
    if (part && part.x === x && part.y === y && part.h === n.h &&
        part.focus === focus && part.ink === root.ink && part.swatch === root.swatch) {
      output.append(part.text)
      for (const t of part.targets) targets.push({...t})
      runs.push(...part.runs)
      return
    }
    const first = targets.length, line = runs.length, groups = regions.length, start = output.finish().length
    const { w, h, key, children } = n
    const ring = key && key === focus ? root.swatch : 0
    const order = layout(24, [n.ink, n.shadow, n.outline, ring, n.icon !== undefined,
      !!key, !!n.layers, !!n.lines, !!children.length], 5)
    for (const i of order) {
      if (i === -1) output.paint(n, x, y, root.ink, ring)
      else if (i === -2) {
        const area = layout(19, [key.charCodeAt(0), left, top, n.x, n.y, w, h], 5)
        if (area.length) targets.push({ ...output.hit(...area), label:n.label || text(n) })
      } else if (i === -3) await plot(output, n, x, y, pause)
      else if (i === -4) {
        runs.push({ text:text(n), x, y, w, h })
        output.line(n, x, y)
      } else if (i === -5) {
        const jobs = layout(5, [n.horizontal, n.py, h, n.content, children.length,
          ...children.flatMap((c,j) => [n.sizes[2*j], n.sizes[2*j+1], c.stretch, c.flex, c.sticky])],
          4*children.length, 2048)
        for (const [j,dy,size,limit] of tuples(jobs, 4)) {
          const c = { ...children[j], y:dy, h:size }
          if (limit < 0) await visit(c, x, y)
          else {
            const first = targets.length, line = runs.length
            const range = await output.record(() => visit(c, x, y))
            regions.push({ range, y:y+dy, height:size, limit, offset:0,
              items:[...targets.slice(first), ...runs.slice(line)] })
          }
        }
      }
    }
    // Only reuse absolute font records. Sticky ranges own mutable offsets
    // and hit generations belong to a commit, never to the saved output.
    if (entry && groups === regions.length) entry.part = {
      x, y, h:n.h, focus, ink:root.ink, swatch:root.swatch, text:output.finish().slice(start),
      targets:targets.slice(first).map(t => ({...t})), runs:runs.slice(line)
    }
  }
  await visit(root, 0, 0)
  return { width, height, targets, runs, regions, content:output.finish(), swatch:root.swatch }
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
