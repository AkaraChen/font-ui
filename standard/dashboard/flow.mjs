import { placeInk } from './layout.mjs'
import { prepare, plot, ticks } from './series.mjs'

const cp = String.fromCharCode
const total = a => a.reduce((x, y) => x + y, 0)
const max = a => Math.max(0, ...a)
const font = '64px Standard'

// Positions are relative to the parent until paint. One source fragment
// can be attached in several independent containers, at different widths.
export function flow(ctx, model, view, focus) {
  function reset() {
    ctx.font = font
    ctx.textRendering = 'geometricPrecision'
  }
  reset()
  const { resolve, matches } = prepare(ctx, model)
  const widths = new Map()
  function advance(c) {
    if (!widths.has(c)) widths.set(c, ctx.measureText(c).width)
    return widths.get(c)
  }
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
    n.h = Math.max(+n.high || 0, n.viewport ? view.height : 0, h + 2 * py)
  }

  const root = box(model.root, view.width)
  place(root, 0, 0, view.width)
  const { width, scale } = view, height = Math.max(1, root.h)
  if (width * height * scale ** 2 > 48e6 || height * scale > 16384) throw Error('Surface capacity')
  ctx.canvas.width = Math.round(width * scale)
  ctx.canvas.height = Math.round(height * scale)
  ctx.scale(scale, scale)
  reset()
  const targets = [], runs = []
  function text(n) {
    return n.letters ? n.letters.map(c => cp(c.charCodeAt(0) % 128)).join('')
      : n.children.map(c => c.label || text(c)).filter(Boolean).join(', ')
  }
  function paint(n, left, top) {
    const x = n.x + left, y = n.y + top
    const { w, h, key, parameter: r } = n
    function surface(ink, pad = 0, offset = 0) {
      if (ink) placeInk(ctx, { ink, parameter: Math.max(0, r - pad),
        x:x+pad, y:y+pad+offset, w:w-2*pad, h:h-2*pad })
    }
    surface(n.shadow, 0, 2)
    if (key && key === focus) surface(root.swatch, -2)
    surface(n.outline)
    surface(n.ink || (n.outline && root.ink), n.outline ? 1 : 0)
    if (key) targets.push({ x, y, w, h, key, label:n.label || text(n) })
    if (n.icon !== undefined) ctx.fillText(cp(0xe4c0 + +n.icon), x + n.px, y + Math.floor((h - 16) / 2))
    if (n.series) plot(ctx, n, x, y)
    if (n.lines) {
      runs.push({ text:text(n), x, y, w, h })
      n.lines.forEach((line, i) => ctx.fillText(line, x, y + n.baseline + n.leading * i))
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
      paint(c, x, y)
    }
  }
  paint(root, 0, 0)
  return { width, height, targets, runs }
}
