import { layout, tuples, unfold } from './port.mjs'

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
  const values = layers.map(c => c.values)
  const [width, ...palette] = layout(17, [w, k, ...style], 1+3*k, 1024)
  const banks = tuples(palette, 3)
  const count = values[0].length
  const xs = layout(14, [width, count], count, 2048)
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
    levels.push(...tuples(layout(15, [h, extent, -stride, input.length/stride, ...input], input.length, 2048), k))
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
          points.push(...unfold(16, [...args,mode], 7, 3))
          await pause()
        }
      }
      paths.set(command.path, points)
      continue
    }
    const {offset:dy, ink, size} = command
    if (![dy,ink,size].every(Number.isSafeInteger)) throw Error('Invalid layer record')
    if (j < 0) {
      // As for the trace, a one-pixel tick may sit on the baseline.
      const edge = j === -1 && size === 1 && dy === h
      if (dy < 0 || size <= 0 || (!edge && dy+size > h)) throw Error('Invalid plane bounds')
      records.push({kind:'plane', mask:j, y:dy, width, size, ink:grid})
    } else {
      const points = paths.get(command.path)
      if (!points) throw Error('Missing path')
      records.push({kind:'path', y:dy, points, ink:banks[j][ink], fill:banks[j][size]})
    }
  }
  return records
}
