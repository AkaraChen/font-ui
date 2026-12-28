import { layout, tuples, unfold } from './port.mjs'

// A trace point is the start of a two-pixel chord, not its ink box.
// Port 16 indexes plots.SLOPES in quarter pixels near zero and whole
// pixels beyond +/-4. Bound both endpoints, the rounded stroke caps
// (0.72 rounded out to 12/16), or the one-pixel overlap under a fill.
function checkPath(points, y, stroke, solid, width, height) {
  if (y < 0 || y > height) throw Error('Invalid path bounds')
  const cap = stroke ? 0.75 : 0
  for (const [x, dy, depth, index] of points) {
    const j = index - 204
    const rise = Math.abs(j) <= 16 ? j / 4 : j - Math.sign(j) * 12
    const start = y + dy / 4, end = start - rise
    // Both the fill edge and its solid tiles bleed horizontally by 7/16.
    if (Math.abs(j) > 204 || x < 1 || x + 3 > width ||
        Math.min(start, end) < cap ||
        Math.max(start, end) + (stroke ? cap : 1) > height ||
        (solid && (depth < 0 || depth > y))) throw Error('Invalid path bounds')
  }
}

// The chart platform accepts a bounded numeric request. No slots,
// components, event channels or document coordinates cross this boundary.
// The result is a sequence of local path and plane records.
// Port 26 supplies sliding references, including the end conditions.
// Negative references index the second vector, starting at -1.
export async function plot(request, pause) {
  const {width:w, height:h, grid, maximum:extent, series:layers, commands} = request
  const records = []
  const k = layers.length
  const style = layers.flatMap(c => [c.fill, c.stroke])
  if (w < 4 || h < 8) throw Error('Invalid chart size')
  const color = c => Number.isInteger(c) && c >= 1 && c <= 10
  if (!style.every(color)) throw Error('Invalid chart palette')
  const values = layers.map(c => c.values)
  const [width, ...palette] = layout(17, [w, k, ...style], 1+3*k, 1024)
  const banks = tuples(palette, 3)
  const count = values[0].length
  // Keep the full ink inside the grant, including a zero sample. Leave
  // one pixel at either end and two below the scale for chord rounding
  // and overlap. Solid tiles still end at the requested baseline.
  const xs = layout(14, [width - 2, count], count, 2048)
  const levels = []
  // Independent measures are single-value rows on the scale port.
  // Earlier programs send increments, accumulated within a k-tuple.
  const stride = request.cumulative ? k : 1
  const batch = Math.floor(12/k)
  if (values.some(v=>v.length !== count)) throw Error('Unequal series')
  if (!Number.isSafeInteger(batch) || batch < 1 || batch*k > 12) throw Error('Invalid batch')
  for (let i=0; i<count; i+=batch) {
    const rows = xs.slice(i, i+batch)
    const input = rows.flatMap((_,j) => values.map(v => v[i+j]))
    const scaled = layout(15, [h - 2, extent, -stride, input.length/stride, ...input], input.length, 2048)
    levels.push(...tuples(scaled.map(q => q + 8), k))
    await pause()
  }
  const paths = new Map()
  for (const command of commands) {
    await pause()
    const j = command.series
    if (!Number.isInteger(j) || j >= k) throw Error('Invalid layer record')
    if (command.kind === 'trace') {
      if (j < 0 || command.path === undefined) throw Error('Invalid path source')
      const points = []
      const spans = layout(26, [count, command.curve], 24)
      for (const [length,mode,...refs] of tuples(spans, 8)) {
        for (let i=0; i<length; i++) {
          const args = refs.map(r => r < 0 ? levels[i + ~r][j] : xs[i+r])
          for (const [x,...point] of unfold(16, [...args,mode], 7, 3))
            points.push([x + 1,...point])
          await pause()
        }
      }
      paths.set(command.path, points)
      continue
    }
    const {offset:dy, ink, size} = command
    if (![dy,ink,size].every(Number.isSafeInteger)) throw Error('Invalid layer record')
    if (j < 0) {
      // Only a one-pixel tick may sit on the baseline. The font paints
      // washes in full four-pixel bands, including the last band.
      const edge = j === -1 && size === 1 && dy === h
      const depth = j === -2 ? 4 * Math.ceil(size / 4) : size
      if (j === -1 && !color(grid)) throw Error('Invalid chart palette')
      if (j < -2 || dy < 0 || size <= 0 || (!edge && dy+depth > h)) throw Error('Invalid plane bounds')
      records.push({kind:'plane', mask:j, y:dy, width, size, ink:grid})
    } else {
      const points = paths.get(command.path)
      if (!points) throw Error('Missing path')
      if ((ink !== 0 && ink !== 1) || (size !== -1 && size !== 2)) throw Error('Invalid path brush')
      checkPath(points, dy, ink === 1, size === 2, w, h)
      records.push({kind:'path', y:dy, points, ink:banks[j][ink], fill:banks[j][size]})
    }
  }
  return records
}
