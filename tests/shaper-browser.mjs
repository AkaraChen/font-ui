import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'

const out = 'test-results/shaper/browser/'
mkdirSync(out, { recursive: true })
const suite = 'dist/shaper/wide/complete/'
const source = readFileSync('shaper/double.lua', 'utf8')
const triple = source.replace('* 2', '* 3').replace('Value ', 'Triple ')
const server = process.env.PREVIEW
  ? null
  : spawn('python3', ['-u', '-m', 'http.server', '0', '--bind', '127.0.0.1', '--directory', 'dist/browser'])
const url = process.env.PREVIEW ||
  'http://127.0.0.1:' + String((await once(server.stdout, 'data'))[0]).match(/port (\d+)/)[1] + '/'
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1360, height: 900 } })
const requests = [], errors = [], cases = []
page.on('request', request => requests.push([request.method(), request.url().slice(url.length)]))
page.on('pageerror', error => errors.push(error.message))
page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })

// Observe the raw boundary, independently of the page's debug readout.
await page.addInitScript(() => {
  window.calls = []
  window.Worker = class extends Worker {
    postMessage(data, ...args) {
      const call = { ...data }
      window.calls.push(call)
      this.addEventListener('message', ({ data }) => {
        call.glyphs = data.result?.glyphs ?? []
        call.ms = data.ms
      }, { once: true })
      super.postMessage(data, ...args)
    }
  }
})

// Find the blue ink in a screenshot. No DOM bounds, row sizes or event
// targets from the page are used to choose the point.
async function ink() {
  await page.mouse.move(0, 0)
  const { width, height, data } = PNG.sync.read(await page.screenshot())
  const rows = []
  for (let y = 0; y < height; y++) {
    let left = width, right = 0, count = 0
    for (let x = 0; x < width; x++) {
      const i = (width * y + x) * 4
      if (data[i] === 32 && data[i + 1] === 100 && data[i + 2] === 239) {
        left = Math.min(left, x)
        right = x
        count++
      }
    }
    if (count < 130) continue
    if (rows.at(-1)?.bottom !== y - 1) rows.push({ top: y, left, right })
    Object.assign(rows.at(-1), { left, right, bottom: y })
  }
  assert.equal(rows.length, 2)
  return rows
}

async function click(index) {
  const rows = await ink()
  const { left, right, top, bottom } = rows[index]
  const x = Math.round(left + (right - left) * .23)
  const y = Math.round((top + bottom) / 2)
  await page.mouse.click(x, y)
  return { x, y }
}

async function check(name, code, events, expected, action, disable = false) {
  const input = code + '--' + events
  await page.waitForFunction(input =>
    window.calls.at(-1)?.input === input && window.calls.at(-1)?.glyphs &&
    !document.getElementById('enabled').disabled, input, { timeout: 8000 })
  const call = await page.evaluate(() => window.calls.at(-1))
  assert.equal(call.disable, disable)
  assert.equal(await page.locator('#raw').textContent(), input)
  assert.equal(await page.locator('#events').textContent(), '--' + events)
  const font = suite + (disable ? 'without.ttf' : 'experiment.ttf')
  const native = spawnSync('dist/shaper/shape-deep-16384', [font, 'wasm'], {
    input: call.input, encoding: 'utf8'
  })
  assert.equal(native.status, disable ? 2 : 0, native.stderr.slice(-300))
  const labels = []
  const reference = native.stdout.trim().split('\n').filter(Boolean).map(line => {
    const [glyph, ...fields] = line.split(' ')
    const match = glyph.match(/^line(\d)\.([A-F0-9]{4})$/)
    if (match) {
      const [, row, hex] = match
      labels[row] = (labels[row] ?? '') + (hex === '2500' ? ' ' : String.fromCodePoint(parseInt(hex, 16)))
    }
    return fields.map(Number)
  })
  assert.deepEqual(labels, expected)
  assert.deepEqual(call.glyphs, reference)
  assert.equal(await page.locator('#output [role=button]').count(), expected.length)
  if (disable) assert.match(await page.locator('#notice').textContent(), /排版失败/)
  writeFileSync(out + name + '.lua', call.input)
  writeFileSync(out + name + '.glyphs', native.stdout)
  writeFileSync(out + name + '.log', native.stderr)
  writeFileSync(out + name + '.json', JSON.stringify(call, null, 2))
  await page.mouse.move(0, 0)
  await page.screenshot({ path: out + name + '.png', fullPage: true })
  cases.push({ name, action, events, labels, count: reference.length, ms: call.ms, nativeExit: native.status })
  console.log(name, events, labels, reference.length, call.ms)
}

try {
  const fontResponse = page.waitForResponse(url + 'experiment.ttf')
  await page.goto(url)
  const bytes = await (await fontResponse).body()
  assert.ok(bytes.equals(readFileSync(suite + 'experiment.ttf')))
  const sha256 = createHash('sha256').update(bytes).digest('hex')
  await check('initial', source, '', ['Value 1', 'Value 3'], 'load')
  const loaded = requests.length
  await page.context().setOffline(true)
  await check('A', source, 'A', ['Value 2', 'Value 3'], await click(0))
  await check('AB', source, 'AB', ['Value 2', 'Value 6'], await click(1))
  await check('ABA', source, 'ABA', ['Value 4', 'Value 6'], await click(0))
  await page.setViewportSize({ width: 360, height: 780 })
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 360)
  await page.waitForFunction(() => window.calls.length === 5)
  await check('reflow', source, 'ABA', ['Value 4', 'Value 6'], 'resize 360')
  const [upper, lower] = await ink()
  const gap = { x: (upper.left + upper.right) / 2, y: (upper.bottom + lower.top) / 2 }
  await page.mouse.click(gap.x, gap.y)
  assert.equal(await page.evaluate(() => window.calls.length), 5)
  await page.screenshot({ path: out + 'gap.png' })
  // Tab from the preceding enabled reset control and continue on the next row.
  await page.focus('#reset')
  await page.keyboard.press('Tab')
  await page.keyboard.press('Space')
  await check('space', source, 'ABAA', ['Value 8', 'Value 6'], 'Tab Space')
  await page.keyboard.press('Tab')
  await page.keyboard.press('Enter')
  await check('enter', source, 'ABAAB', ['Value 8', 'Value 12'], 'Tab Enter')
  await page.setViewportSize({ width: 1360, height: 900 })
  await page.waitForFunction(() => window.calls.length === 8)
  await check('wide', source, 'ABAAB', ['Value 8', 'Value 12'], 'resize 1360')
  await page.fill('#source', triple)
  await page.click('#apply')
  await check('edit', triple, '', ['Triple 1', 'Triple 3'], 'run')
  await check('edit-A', triple, 'A', ['Triple 3', 'Triple 3'], await click(0))
  await check('edit-AB', triple, 'AB', ['Triple 3', 'Triple 9'], await click(1))
  await check('edit-ABA', triple, 'ABA', ['Triple 9', 'Triple 9'], await click(0))
  await page.uncheck('#enabled')
  await check('no-table', triple, 'ABA', [], 'disable', true)
  await page.check('#enabled')
  await check('restored', triple, 'ABA', ['Triple 9', 'Triple 9'], 'enable')
  await page.fill('#source', 'return function(')
  await page.click('#apply')
  await page.click('#restore')
  await check('rollback', triple, 'ABA', ['Triple 9', 'Triple 9'], 'rollback')
  assert.equal(requests.length, loaded)
  assert.ok(requests.every(([method]) => method === 'GET'))
  assert.deepEqual(errors, [])
  writeFileSync(out + 'browser.json', JSON.stringify({
    browser: browser.version(), sha256, requests, offlineAfterLoad: true, gap, cases
  }, null, 2))
} finally {
  await browser.close()
  server?.kill()
}
