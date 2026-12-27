import { advance } from './port.mjs'
import { compose } from './text.mjs'
import { prepare, plot, ticks } from './series.mjs'

const cp = String.fromCharCode
const total = a => a.reduce((x, y) => x + y, 0)
const max = a => Math.max(0, ...a)

// Positions are relative to the parent until paint. One source fragment
// can be attached in several independent containers, at different widths.
export function flow(model, view, focus) {
  const { resolve, matches } = prepare(model)
  function expand(list, available, record, depth = 0) {
    if (depth > 48) throw Error('Circular slot')
    return list.flatMap(n => {
      if (view.width < +n.minWidth || view.width >= +n.maxWidth) return []
      if (!model.enabled(n) || available < +n.above || available >= +n.below) return []
      if (n.selectBy && !matches(n, record)) return []
      return n.slot ? expand(model.get(n.slot), available, n.record || record, depth + 1)
        : [record ? {...n, record} : n]
    })
  }
  function box(source, available, depth = 0) {
    if (depth > 48) throw Error('Circular flow')
    const n = resolve(source)
    n.row = n.horizontal === 1
    n.px = Number(n.px ?? n.pad)
    n.py = Number(n.py ?? n.pad)
    n.flex ||= !!n.grow
    n.x = n.y = 0
    const basis = +n.wide || available
    const inside = basis - 2 * n.px
    n.children = expand(n.children, basis, n.record).map(c => box(c, n.row ? basis : inside, depth + 1))
    const natural = n.children.map(c => c.natural)
    const span = n.letters ? Math.ceil(total(n.letters.map(advance)))
      : n.icon !== undefined ? 16
      : n.row ? total(natural) + Math.max(0, natural.length - 1) * n.gap
      : max(natural)
    n.natural = +n.wide || 2 * n.px + Math.max(span, n.span || 0)
    n.basis = available
    n.sourceNode = source
    return n
  }
  function wrap(n, width) {
    const lines = []
    let i = 0
    while (i < n.letters.length) {
      let j = i, space = -1, sum = 0
      for (; j < n.letters.length; j++) {
        const c = n.letters[j]
        if (c.charCodeAt(0) % 128 === 32) space = j
        sum += advance(c)
        if (sum > width && j !== i) break
      }
      const stop = j < n.letters.length && space > i ? space : j
      lines.push(n.letters.slice(i, stop).join(''))
      i = stop < j || space === j ? stop + 1 : j
    }
    n.lines = lines
    return n.leading * lines.length
  }
  function place(n, x, y, w) {
    // A flexible child establishes its responsive scope once the other
    // siblings' intrinsic spans are known.
    if (n.grow && w !== n.basis) Object.assign(n, box(n.sourceNode, w))
    Object.assign(n, { x, y, w })
    const { children, gap, px, py } = n
    const width = w - 2 * px
    let h = 0
    if (n.letters) h = wrap(n, width)
    else if (n.span !== undefined) h = Math.max(0, n.span)
    else if (n.icon !== undefined) h = 16
    else if (n.series) h = +n.high
    else if (n.ticks) {
      n.children = ticks(n, width, c => box(c, width))
      for (const c of n.children) place(c, c.x, 0, c.natural)
      h = max(n.children.map(c => c.h))
    }
    else if (n.grid && children.length) {
      const count = children.length
      let cols = Math.max(1, Math.min(count, Math.floor((width + gap) / (+n.grid + gap))))
      cols = Math.ceil(count / Math.ceil(count / cols))
      for (let i = 0; i < count; i += cols) {
        const row = children.slice(i, i + cols)
        const edge = j => Math.floor((width + gap) * j / cols)
        row.forEach((c, j) => place(c, px + edge(j), py + h, edge(j + 1) - edge(j) - gap))
        const size = max(row.map(c => c.h))
        for (const c of row) c.h = size
        h += size + (i + cols < count ? gap : 0)
      }
    } else if (n.row) {
      let free = width - Math.max(0, children.length - 1) * gap
      let flex = 0, left = px
      for (const c of children) c.flex ? flex++ : free -= c.natural
      for (const c of children) {
        let span = c.natural
        if (c.flex) {
          span = Math.max(0, Math.floor(free / flex--))
          free -= span
        } else if (free < 0 && c.letters) {
          const shrink = Math.min(-free, Math.max(0, span - 16))
          span -= shrink
          free += shrink
        }
        place(c, left, py, span)
        h = Math.max(h, c.h)
        left += span + gap
      }
    } else {
      for (const c of children) {
        place(c, px, py + h, +c.wide || width)
        h += c.h + gap
      }
      if (children.length) h -= gap
    }
    n.content = h
    const minimum = n.viewport === 'sticky' ? view.visibleHeight ?? view.height : n.viewport && view.height
    n.h = Math.max(+n.high || 0, minimum || 0, h + 2 * py)
  }

  const root = box(model.root, view.width)
  place(root, 0, 0, view.width)
  const width = view.width, height = Math.max(1, root.h)
  if (!(width > 0 && width <= 8184 && height <= 8184)) throw Error('Layout capacity')
  const output = compose(view.density)
  const targets = [], runs = [], regions = []
  function text(n) {
    return n.letters ? n.letters.map(c => cp(c.charCodeAt(0) % 128)).join('')
      : n.children.map(c => c.label || text(c)).filter(Boolean).join(', ')
  }
  function paint(n, left, top) {
    const x = n.x + left, y = n.y + top
    const { w, h, key, parameter: r } = n
    function surface(ink, pad = 0, offset = 0) {
      if (ink) output.surface(ink, Math.max(0, r - pad), x+pad, y+pad+offset, w-2*pad, h-2*pad)
    }
    surface(n.shadow, 0, 2)
    if (key && key === focus) surface(root.swatch, -2)
    surface(n.outline)
    surface(n.ink || (n.outline && root.ink), n.outline ? 1 : 0)
    if (key) targets.push({ x, y, w, h, key, label:n.label || text(n) })
    if (n.icon !== undefined) output.glyph(cp(0xe4c0 + +n.icon), x + n.px, y + Math.floor((h - 16) / 2))
    if (n.series) plot(output, n, x, y)
    if (n.lines) {
      runs.push({ text:text(n), x, y, w, h })
      n.lines.forEach((line, i) => output.line(line, x, y + n.baseline + n.leading * i))
    }
    let shift = 0
    for (const c of n.children) {
      if (n.row) {
        if (c.stretch) c.h = h - 2 * n.py
        else c.y = Math.floor((h - c.h) / 2)
      } else if (c.flex) {
        const extra = h - 2 * n.py - n.content - shift
        c.h += extra
        shift += extra
      } else c.y += shift
      if (c.viewport === 'sticky') {
        const first = targets.length, line = runs.length
        const range = output.record(() => paint(c, x, y))
        regions.push({
          range, y: y + c.y, height: c.h, limit: h - n.py - c.y - c.h, offset: 0,
          items: [...targets.slice(first), ...runs.slice(line)]
        })
      } else paint(c, x, y)
    }
  }
  paint(root, 0, 0)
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
