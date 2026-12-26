import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { launch, suite, compare, availableHeight, coordinator, action, settle, command } from './shaper-driver.mjs'

const out = 'test-results/shaper/visitors/'
mkdirSync(out, { recursive: true })
const source = readFileSync('shaper/browser/site/dashboard.lua', 'utf8')
const desktop = { width: 1440, height: 820 }
const { server, url, browser, page, errors, requests } = await launch(desktop, { hasTouch: true })
const cases = []
let checked = 0

// Decode actual ink from the standalone shaper. Each chord is named by
// horizontal length and signed rise in quarter pixels, not by data index.
function inspect(stdout, code, days) {
  const data = [...code.matchAll(/\{"(\w+ \d+)", (\d+), (\d+)\}/g)]
    .slice(-days).map(([, date, d, m]) => ({ date, d: +d, m: +m }))
  assert.equal(data.length, days)
  const period = data[0].date + ' - ' + data.at(-1).date
  const sums = ['d', 'm'].map(k => data.reduce((s, row) => s + row[k], 0))
  const edges = { ink: [], muted: [], graphite: [], silver: [] }
  const texts = {}, ticks = [], corners = []
  let top, base, lastX
  for (const line of stdout.trim().split('\n')) {
    const [glyph, , id, , dx, dy] = line.split(' ')
    const x = dx / 16, y = -dy / 16
    if (id !== '0') continue
    const [, kind, color, width, rise] = glyph.split('.')
    if (base && kind === 'brand') break // Next section after the axis.
    if (kind === 'edge') edges[color].push([x, y, +width, rise / 4])
    if (kind === 'wash') {
      top ??= y
      base = y + 4
    }
    if (kind === 'border' && color === 'r14') corners[width] = { x, y }
    if (!corners.length || !['brand', 'muted', 'badge', 'small'].includes(kind)) continue
    const ch = String.fromCharCode(parseInt(color, 16))
    if (base && kind === 'small') {
      if (!ticks.length || x - lastX > 10) {
        if (ticks.length) assert.ok(x - lastX >= 16, 'axis labels crowded')
        ticks.push({ x, text: '' })
      }
      ticks.at(-1).text += ch
      lastX = x
    } else texts[kind] = (texts[kind] ?? '') + ch
  }
  assert.equal(texts.brand, 'Total Visitors')
  assert.equal(texts.muted, period)
  assert.equal(texts.small, 'DesktopMobile')
  assert.equal(texts.badge, sums.map(v => v.toLocaleString('en-US')).join(''))
  assert.deepEqual(edges.graphite, edges.ink)
  assert.deepEqual(edges.silver, edges.muted)
  const peak = Math.max(...data.map(({ d, m }) => d + m))
  const scale = (base - top - 6) / peak
  const left = edges.ink[0][0]
  const end = edges.ink.at(-1)
  const width = end[0] + end[2] - left
  const labels = ticks.map(t => t.text)
  assert.equal(labels[0], data[0].date)
  assert.equal(labels.at(-1), data.at(-1).date)
  let previous = -1
  for (const tick of ticks) {
    const index = data.findIndex(row => row.date === tick.text)
    assert.ok(index > previous)
    assert.ok(Math.abs(tick.x - left - index * width / (days - 1)) < 46)
    previous = index
  }

  // Verify every day's two ordinates, including the last endpoint. Interior
  // knots can move one pixel sideways and half a pixel vertically.
  const samples = data.map((row, i) => ({
    ...row, x: left + 2 * Math.round(i * width / (days - 1) / 2)
  }))
  for (const color of ['ink', 'muted']) {
    const heights = new Map()
    let x = left, y = edges[color][0][1]
    for (const [px, py, run, rise] of edges[color]) {
      assert.equal(px, x)
      assert.equal(py, y)
      heights.set(x, base - y)
      x += run
      y -= rise
    }
    heights.set(x, base - y)
    assert.equal(x, left + width)
    for (const row of samples) {
      const expected = (row.d + (color === 'muted' ? row.m : 0)) * scale
      row[color] = heights.get(row.x)
      assert.ok(Math.abs(row[color] - expected) <= 0.501, row.date + ' ' + color)
    }
  }
  return { period, sums, labels, samples, top, base, left, plotWidth: width,
    box: [corners[2].x - 14, corners[2].y - 14, corners[0].x + 14, corners[0].y + 14] }
}

async function check(name, tape, expected, code = source) {
  const { width, height } = page.viewportSize()
  const surfaceHeight = await availableHeight(page)
  const input = code + `--@${width}x${surfaceHeight}:${tape}`
  const state = await settle(page, input)
  assert.equal(state.error, '')
  assert.equal(state.tape, tape)
  const calls = await page.evaluate(start => window.calls.slice(start), checked)
  checked += calls.length
  const hits = await page.evaluate(() => window.hits.splice(0))
  const inputs = calls.map(c => c.input.split('--@').at(-1))
  const windows = [expected].flat()
  assert.equal(calls.length, windows.length)
  const days = windows.at(-1)
  let plot
  for (const [i, call] of calls.entries()) {
    const { native } = compare(call)
    const prefix = out + name + '-' + i
    writeFileSync(prefix + '.json', JSON.stringify(call))
    writeFileSync(prefix + '.glyphs', native.stdout)
    plot = inspect(native.stdout, code, windows[i])
  }
  const bounds = await page.evaluate(() => {
    const { glyphs, metrics } = window.calls.at(-1)
    const [marker, , , width, height] = glyphs[0]
    const clipped = glyphs.some(([gid, , , dx, dy]) => {
      if (gid === marker) return false
      const [, bx, by, w, h] = metrics[gid]
      return dx + bx < 0 || dy + by > 0 || dx + bx + w > width || dy + by + h < height
    })
    return { clipped, scrollWidth: document.documentElement.scrollWidth, buttons: window.state.boxes }
  })
  bounds.rendered = await coordinator(page).evaluate(() => self.draws.length)
  if (name.startsWith('key-')) {
    bounds.rendered -= await page.evaluate(() => window.cursor.glyphs.length - 1)
  }
  assert.equal(bounds.scrollWidth, width)
  assert.equal(bounds.clipped, false)
  const glyphs = calls.at(-1).glyphs
  assert.equal(bounds.rendered, glyphs.filter(g => g[0] !== glyphs[0][0]).length)
  const cards = bounds.buttons.filter(b => 'ABCD'.includes(b.key))
  assert.equal(plot.box[0], cards[0].x)
  assert.equal(plot.box[2], Math.max(...cards.map(b => b.x + b.width)))
  assert.ok(plot.box[1] > Math.max(...cards.map(b => b.y + b.height)))
  assert.ok(cards[0].label.includes(tape.includes('A') ? '$1,111.11' : '$1,250.00'))
  const active = bounds.buttons.filter(b => 'ntw'.includes(b.key)).filter(b => b.label.includes('selected'))
  assert.deepEqual(active.map(b => b.label), [`Last ${days} days, selected, ${plot.period}`])
  const png = await page.locator('canvas').screenshot({ path: out + name + '.png' })
  const item = { name, width, height, surfaceHeight, hits, inputs, days, ...plot, ...bounds,
    glyphs: calls.at(-1).glyphs.length, ms: calls.at(-1).ms }
  cases.push(item)
  console.log(name, inputs, plot.period, plot.sums, plot.labels.length)
  return PNG.sync.read(png)
}

const button = key => ({ click: () => action(page, key), tap: () => action(page, key, true) })
async function resize(width, height = 820) {
  await page.setViewportSize({ width, height })
}

try {
  const response = page.waitForResponse(url + 'experiment.ttf')
  await page.goto(url)
  const font = await (await response).body()
  assert.ok(font.equals(readFileSync(suite + 'experiment.ttf')))
  await check('desktop', '', 90)
  const loaded = requests.length
  await page.context().setOffline(true)
  // The segmented control's background is passive, including its 2px gaps.
  const [first, second] = cases[0].buttons.filter(b => 'ntw'.includes(b.key))
  assert.ok(first.x + first.width < second.x)
  const before = await page.evaluate(() => window.responses)
  await page.mouse.click((first.x + first.width + second.x) / 2, first.y + first.height / 2)
  await page.waitForFunction(n => window.responses > n, before)
  assert.equal(await page.evaluate(() => window.calls.length), checked)
  assert.deepEqual(await page.evaluate(() => window.hits), [])
  await button('t').click()
  await check('month', 't', 30)
  await button('w').click()
  const original = await check('week', 'tw', 7)
  await button('n').click()
  await check('quarter', 'twn', 90)
  for (const [key, tape, days] of [['Tab', 'twnt', 30], ['Tab', 'twntw', 7],
    ['Shift+Tab', 'twntwt', 30], ['Shift+Tab', 'twntwtn', 90]]) {
    await page.keyboard.press(key)
    await page.keyboard.press(days === 30 ? 'Space' : 'Enter')
    await check('key-' + tape, tape, days)
    assert.equal(await page.evaluate(() => window.state.focus), tape.at(-1))
  }

  await page.evaluate(() => { window.ui.postMessage({ type: 'hold' }) })
  await button('t').click()
  await page.waitForFunction(() => window.release)
  for (const key of 'wnt') await button(key).click()
  await page.evaluate(() => window.release())
  let tape = 'twntwtntwnt'
  await check('burst', tape, [30, 7, 90, 30])
  assert.deepEqual(cases.at(-1).inputs, [3, 2, 1, 0].map(n => `1440x${cases[0].surfaceHeight}:` + tape.slice(0, tape.length - n)))
  assert.equal(cases.at(-1).hits.map(h => h.row).join(''), 'twnt')
  await button('A').click()
  await check('card', tape += 'A', 30)
  await resize(1280)
  await check('expanded', tape, 30)
  await button('s').click()
  await check('folded', tape += 's', 30)
  await button('s').click()
  await check('reopened', tape += 's', 30)
  for (const width of [390, 320]) {
    await resize(width, 844)
    await check(width + '-month', tape, 30)
    for (const [key, days] of [['w', 7], ['n', 90], ['t', 30]]) {
      await button(key).tap()
      await check(width + '-' + days, tape += key, days)
    }
    for (const state of ['open', 'closed']) {
      await button('m').click()
      await check(width + '-' + state, tape += 'm', 30)
    }
  }

  await resize(desktop.width)
  await check('wide', tape, 30)
  const edited = source.replace('{"Dec 27", 137, 110}', '{"Dec 27", 137, 445}')
  await command(page, 'apply', edited)
  await check('edited', '', 90, edited)
  await button('w').click()
  const changed = await check('edited-week', 'w', 7, edited)
  const { left, plotWidth, top, base, samples } = cases.at(-1)
  const day = samples[2]
  assert.equal(day.date, 'Dec 27')
  const previous = cases.find(c => c.name === 'week').samples
  assert.deepEqual(samples.map(s => s.ink), previous.map(s => s.ink))
  assert.ok(day.muted - previous[2].muted > 80)
  // Changing one value also changes the tangents at adjacent knots, so
  // interpolation can affect up to two intervals on either side.
  let pixels = 0, central = 0
  for (let x = left; x < left + plotWidth; x++) {
    for (let y = top; y < base; y++) {
      const offset = (y * original.width + x) * 4
      if (Math.abs(original.data[offset] - changed.data[offset]) < 8) continue
      assert.ok(x <= samples[4].x + 2, 'unrelated day changed')
      if (x >= samples[1].x && x <= samples[3].x) central++
      pixels++
    }
  }
  assert.ok(central > 5000 && central > pixels * 0.9)
  assert.equal(requests.length, loaded)
  assert.deepEqual(errors, [])
  writeFileSync(out + 'summary.json', JSON.stringify({ browser: browser.version(), checked,
    sha256: createHash('sha256').update(font).digest('hex'), requests, pixels, central, cases }, null, 2))
} finally {
  await browser.close()
  server?.kill()
}
