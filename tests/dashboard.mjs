import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { launch, suite, compare } from './shaper-driver.mjs'

const out = 'test-results/shaper/dashboard/'
mkdirSync(out, { recursive: true })
const source = readFileSync('shaper/browser/site/dashboard.lua', 'utf8')
const desktop = { width: 1440, height: 820 }
const { server, url, browser, page, requests, errors } = await launch(desktop, { hasTouch: true })
const cases = [], gaps = []
const current = ['$1,250.00', '1,234', '45,678', '4.5%']
const previous = ['$1,111.11', '1,543', '40,603', '4.3%']
const mixed = [...previous.slice(0, 2), ...current.slice(2)]
let checked = 0

// Decode the visible Geist glyphs, independently of ARIA labels or Lua data.
function replay(call, name) {
  const { native } = compare(call)
  const values = {}, titles = {}, trends = {}, baseline = {}
  for (const line of native.stdout.trim().split('\n')) {
    const [glyph, , id, , , y] = line.split(' ')
    const key = String.fromCharCode(Number(id))
    const match = glyph.match(/^ui\.(large|muted|badge)\.([0-9A-F]{2})$/)
    if (!match || !/^[A-Z]$/.test(key)) continue
    const text = { large: values, muted: titles, badge: trends }[match[1]]
    if (text === titles) {
      if (titles[key] && baseline[key] !== y) titles[key] += '\n'
      baseline[key] = y
    }
    text[key] = (text[key] ?? '') + String.fromCharCode(parseInt(match[2], 16))
  }
  writeFileSync(out + name + '.lua', call.input)
  writeFileSync(out + name + '.json', JSON.stringify(call))
  writeFileSync(out + name + '.glyphs', native.stdout)
  writeFileSync(out + name + '.log', native.stderr.replace(/0x[\da-f]+\)/gi, 'module)'))
  return { values: Object.values(values), titles, trends, nativeExit: native.status }
}

async function check(name, events, columns, expected, code = source, disable = false) {
  const { width, height } = page.viewportSize()
  const input = code + `--@${width}x${height}:${events}`
  await page.waitForFunction(input => window.calls.at(-1)?.input === input &&
    !document.getElementById('enabled').disabled, input, { timeout: 8000 })
  const calls = await page.evaluate(start => window.calls.slice(start), checked)
  checked += calls.length
  assert.ok(calls.length)
  const call = calls.at(-1)
  assert.equal(call.disable, disable)
  assert.equal(await page.textContent('#raw'), input)
  assert.equal(await page.textContent('#events'), '--' + events)
  const decoded = calls.map((item, i) => replay(item, item === call ? name : name + '-' + i)).at(-1)
  const boxes = await page.locator('#output [role=button]').evaluateAll(groups => groups.map(g => {
    const { x, y, width, height } = g.getBoundingClientRect()
    return { key: g.dataset.row, label: g.getAttribute('aria-label'), x, y, width, height }
  }))
  assert.deepEqual(decoded.values, expected)
  if (disable) {
    assert.equal(boxes.length, 0)
    assert.match(await page.textContent('#notice'), /Wasm 表已关闭.*排版失败/)
  } else {
    assert.equal(await page.textContent('#notice'), '')
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width)
    const cards = boxes.slice(2, -3)
    assert.deepEqual(boxes.slice(-3).map(b => b.key), ['n', 't', 'w'])
    assert.equal(cards.length, expected.length)
    assert.equal(cards.filter(b => b.y === cards[0].y).length, columns)
    for (const [i, box] of boxes.entries()) {
      assert.ok(box.label && box.x >= 0 && box.x + box.width <= width)
      if (cards.includes(box)) {
        assert.ok(box.width >= 230 && box.height >= 170)
        assert.ok(box.label.includes(expected[i - 2]))
      }
      for (const other of boxes.slice(i + 1)) {
        assert.ok(box.x + box.width <= other.x || other.x + other.width <= box.x ||
          box.y + box.height <= other.y || other.y + other.height <= box.y)
      }
    }
  }
  const hits = await page.evaluate(() => window.hits.splice(0))
  const inputs = calls.map(c => c.input.split('--@').at(-1))
  cases.push({ name, width, height, hits, inputs, boxes, count: call.glyphs.length, ms: call.ms, ...decoded })
  console.log(name, inputs, decoded.values, call.glyphs.length, call.ms)
  await page.screenshot({ path: out + name + '.png' })
  return cases.at(-1)
}

// Locate the first four borders from screenshot pixels before doing any
// pointer hit testing. Click at the same height within each outline.
async function borders() {
  const { width, height, data } = PNG.sync.read(await page.screenshot())
  for (let y = 60; y < height; y++) {
    const runs = []
    let start
    for (let x = 0; x < width; x++) {
      const i = 4 * (y * width + x)
      if (data[i] === 227 && data[i + 1] === 227 && data[i + 2] === 229) start ??= x
      else if (start !== undefined) {
        if (x - start > 220) runs.push({ x: Math.floor((start + x) / 2), y: y + 71 })
        start = undefined
      }
    }
    if (runs.length === 4) return runs
  }
  assert.fail('four card outlines missing')
}

async function gap(x, y) {
  const count = await page.evaluate(() => window.calls.length)
  await page.mouse.click(x, y)
  assert.equal(await page.evaluate(() => window.calls.length), count)
  assert.deepEqual(await page.evaluate(() => window.hits), [])
  gaps.push({ x, y, ...page.viewportSize(), count })
}

async function click({ x, y }) {
  await page.mouse.click(x, y)
}

async function hold(action) {
  await page.evaluate(() => { window.hold = true })
  await action()
  await page.waitForFunction(() => window.release)
}

async function release() {
  await page.evaluate(() => {
    window.release()
    delete window.release
  })
}

try {
  const response = page.waitForResponse(url + 'experiment.ttf')
  await page.goto(url)
  const font = await (await response).body()
  assert.ok(font.equals(readFileSync(suite + 'experiment.ttf')))
  const sha256 = createHash('sha256').update(font).digest('hex')
  const first = await check('desktop', '', 4, current)
  assert.deepEqual(Object.values(first.trends), ['+12.5%', '-20%', '+12.5%', '+4.5%'])
  const loaded = requests.length
  await page.context().setOffline(true)
  const points = await borders()
  const [a, b] = first.boxes.slice(2)
  await gap((a.x + a.width + b.x) / 2, points[0].y)
  for (const [i, point] of points.entries()) {
    await click(point)
    const state = await check('click-' + i, 'ABCD'.slice(0, i + 1), 4,
      [...previous.slice(0, i + 1), ...current.slice(i + 1)])
    assert.equal(state.hits[0].row, 'ABCD'[i])
  }
  await page.keyboard.press('Space')
  await check('space', 'ABCDD', 4, [...previous.slice(0, 3), current[3]])
  await page.keyboard.press('Shift+Tab')
  await page.keyboard.press('Enter')
  await check('enter', 'ABCDDC', 4, mixed)
  await page.setViewportSize({ width: 1280, height: 820 })
  const expanded = await check('expanded', 'ABCDDC', 2, mixed)
  assert.equal(await page.evaluate(() => document.activeElement.dataset.row), 'C')
  const [top, , bottom] = expanded.boxes.slice(2)
  await gap(top.x + 80, (top.y + top.height + bottom.y) / 2)
  await page.locator('[data-row=s]').click()
  await check('folded', 'ABCDDCs', 4, mixed)
  await page.keyboard.press('Enter')
  await check('reopened', 'ABCDDCss', 2, mixed)
  await page.setViewportSize({ width: 390, height: 844 })
  await check('phone', 'ABCDDCss', 1, mixed)
  await page.locator('[data-row=C]').tap()
  const phone = await check('phone-C', 'ABCDDCssC', 1, [...previous.slice(0, 3), current[3]])
  await page.locator('[data-row=m]').click()
  await check('rail', 'ABCDDCssCm', 1, phone.values)
  await page.setViewportSize({ width: 320, height: 844 })
  await check('small', 'ABCDDCssCm', 1, phone.values)
  await page.locator('[data-row=p]').click()
  await check('all', 'ABCDDCssCmp', 1, previous)
  await page.locator('[data-row=p]').click()
  await check('current', 'ABCDDCssCmpp', 1, current)

  // Keep the worker busy across two resizes and keyboard input.
  await page.focus('[data-row=A]')
  await hold(() => page.setViewportSize({ width: 960, height: 820 }))
  await page.setViewportSize(desktop)
  await page.keyboard.press('Space')
  await page.keyboard.press('Tab')
  await page.keyboard.press('Enter')
  await release()
  const burst = await check('burst', 'ABCDDCssCmppAB', 4, mixed)
  assert.deepEqual(burst.inputs, ['960x820:ABCDDCssCmpp', '1440x820:ABCDDCssCmppA', '1440x820:ABCDDCssCmppAB'])
  assert.deepEqual(burst.hits.map(h => h.row), ['A', 'B'])

  await page.locator('main > details > summary').click()
  await page.uncheck('#enabled')
  await check('no-table', 'ABCDDCssCmppAB', 0, [], source, true)
  await page.check('#enabled')
  await check('restored', 'ABCDDCssCmppAB', 4, mixed)

  await page.click('#reset')
  await check('reset', '', 4, current)
  await hold(() => click(points[0]))
  await click(points[1])
  await click(points[0])
  await release()
  const queued = await check('queued', 'ABA', 4, [current[0], previous[1], ...current.slice(2)])
  assert.deepEqual(queued.inputs, ['1440x820:A', '1440x820:AB', '1440x820:ABA'])
  assert.deepEqual(queued.hits.map(h => h.row), ['A', 'B', 'A'])

  const edited = source.replace('local function Metric', `
table.insert(metrics, 1, table.remove(metrics, 4))
metrics[2][1] = "Subscription revenue across all regions"
table.insert(metrics, {"Orders", {"823", "+6%", "More orders"}, {"776", "-2%", "Fewer orders"}})
local function Metric`)
  await page.fill('#source', edited)
  await hold(() => page.click('#apply'))
  await click(points[0])
  assert.equal(await page.locator('#output [role=button]').count(), 0)
  await release()
  const changed = await check('edited', '', 3, ['4.5%', ...current.slice(0, 3), '823'], edited)
  assert.ok(changed.titles.B.startsWith('Subscription revenue across all\nregions\n'))
  assert.deepEqual(changed.hits, [])
  await page.locator('[data-row=E]').click()
  await check('edited-E', 'E', 3, ['4.5%', ...current.slice(0, 3), '776'], edited)

  const failing = source.replace('previous = not previous', 'assert(key ~= "B") previous = not previous')
  await page.fill('#source', failing)
  await page.click('#apply')
  await check('before-error', '', 4, current, failing)
  await hold(() => click(points[0]))
  await click(points[1])
  await click(points[0])
  await release()
  await page.waitForSelector('#restore')
  assert.equal(await page.textContent('#events'), '--A')
  assert.equal(await page.locator('#output [role=button]').count(), 0)
  await page.click('#restore')
  const recovered = await check('recovered', 'A', 4, [previous[0], ...current.slice(1)], failing)
  assert.deepEqual(recovered.inputs, ['1440x820:A', '1440x820:AB', '1440x820:A'])
  assert.deepEqual(recovered.hits.map(h => h.row), ['A', 'B', 'A'])
  assert.equal(requests.length, loaded)
  assert.deepEqual(errors, [])
  assert.ok(requests.every(([method]) => method === 'GET'))
  writeFileSync(out + 'summary.json', JSON.stringify({
    browser: browser.version(), sha256, requests, offlineAfterLoad: true, checked, gaps, cases
  }, null, 2))
} finally {
  await browser.close()
  server?.kill()
}
