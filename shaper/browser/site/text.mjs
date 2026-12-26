// The first zero-ink glyph encodes the frame. Further copies carry names.
// Frames use event clusters. Older rows use their baseline and ordinal.
export function position({ glyphs, metrics, frame, controls, upem }, width) {
  if (!frame && !controls) throw new Error('Invalid font output')
  const [marker, , , w, h] = glyphs[0]
  const text = [], groups = []
  let pen = 0, group, name = '', transitions = 0
  for (const [gid, cluster, advance, dx, dy] of glyphs) {
    if (frame && gid === marker) {
      if (cluster) name += String.fromCharCode(dx)
      else if (!dy) transitions = dx
      continue
    }
    const id = frame ? cluster : dy
    if (id !== group?.id) {
      const key = frame ? (id && String.fromCharCode(id)) : String.fromCharCode(65 + groups.length)
      group = { id, key, label: frame ? name : key, left: Infinity, top: Infinity,
        right: -Infinity, bottom: -Infinity }
      groups.push(group)
      name = ''
    }
    const [cp, bx, by, bw, bh] = metrics[gid]
    if (!cp) throw new Error('Unmapped glyph')
    const x = pen + dx, y = -dy
    text.push([String.fromCodePoint(cp), x, y])
    if (bw && bh) {
      group.left = Math.min(group.left, x + bx)
      group.top = Math.min(group.top, y - by)
      group.right = Math.max(group.right, x + bx + bw)
      group.bottom = Math.max(group.bottom, y - by - bh)
    }
    pen += advance
  }
  const left = frame ? 0 : Math.min(...groups.map(r => r.left))
  const top = frame ? 0 : Math.min(...groups.map(r => r.top))
  const right = frame ? w : Math.max(...groups.map(r => r.right))
  const bottom = frame ? -h : Math.max(...groups.map(r => r.bottom))
  const scale = width / (right - left)
  const boxes = groups.filter(r => r.key && r.right > r.left).map(r => ({
    key: r.key, label: r.label, x: (r.left - left) * scale, y: (r.top - top) * scale,
    width: (r.right - r.left) * scale, height: (r.bottom - r.top) * scale
  }))
  return { boxes, transitions, width, height: Math.ceil((bottom - top) * scale), size: upem * scale,
    text: text.map(([c, x, y]) => [c, (x - left) * scale, (y - top) * scale]) }
}

export function hit(boxes, x, y) {
  return boxes.find(b => b.x <= x && x < b.x + b.width && b.y <= y && y < b.y + b.height)
}

export function write(ctx, frame, display, x = 0, y = 0) {
  // Unregistering the face alone may leave a cached match. The negative
  // control requests an unregistered family with identical text and origins.
  ctx.font = frame.size + 'px ' + (display ? 'ShapedUI' : 'Unregistered')
  ctx.fontKerning = 'none'
  ctx.textRendering = 'geometricPrecision'
  for (const [ch, dx, dy] of frame.text) ctx.fillText(ch, x + dx, y + dy)
}
