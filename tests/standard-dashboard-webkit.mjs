// WebKit can spend minutes inside a single module. Check the real startup
// first, then isolate the unchanged revenue card and action in a small root.
// This is not a full-page pass. Run ENGINE=webkit in the paint suite for that.
import assert from 'node:assert/strict'
import { readFileSync, mkdirSync, writeFileSync } from 'node:fs'
import { webkit } from 'playwright'
import { PNG } from 'pngjs'
import { audit, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const url = await dashboardSite(process.argv[2])
assert.ok(url?.endsWith('/'))
const dir = process.env.SHOTS || 'test-results/paint'
mkdirSync(dir, { recursive: true })
const browser = await webkit.launch({ executablePath: process.env.WK })
const report = { version: browser.version(), fullPage: 'not assessed', captures: [], cardProgress: [] }
async function open() {
  const page = await browser.newPage({ viewport: { width: 393, height: 852 }, deviceScaleFactor: 2 })
  page.setDefaultTimeout(300000)
  page.on('pageerror', e => console.error(e))
  await page.addInitScript(() => {
    Object.defineProperty(globalThis, 'WebAssembly', { value: undefined, configurable: true })
    window.stages = []
    addEventListener('presentation', ({ detail }) => {
      if (detail.pending) stages.push([Math.round(performance.now()), detail.message])
    })
  })
  await instrument(page)
  return page
}
async function check(page) {
  return {
    ...await audit(page),
    ...await page.evaluate(() => ({
      stages, screens: seen.map(s => [s.at, s.targets?.length, s.error]),
      starts: probes.map(p => [p.cells, p.fuel, p.start])
    }))
  }
}
async function capture(page, label) {
  const file = 'webkit-' + label + '.png'
  const png = PNG.sync.read(await page.screenshot({ path: dir + '/' + file }))
  report.captures.push(file)
  return png
}
// A Range can cause WebKit to shape the entire module again for every
// byte. Apply the stall timeout to *progress*, not to the sum of those
// reads. Keep the latest byte and module counts if a runner stalls.
async function waitForCard(page) {
  let position = -1
  let lastSave = 0
  for (;;) {
    const handle = await page.waitForFunction(previous => {
      if (seen.length || document.querySelector('.retry')) return { done: true }
      const current = stages.at(-1)
      const count = current?.[1].match(/(\d+) \/ \d+ modules/)
      if (!count) return false
      const bytes = current[1].match(/Reading record · (\d+) bytes/)
      // The Latin reader doubles the prefix (64, 128, ... cells) and
      // validates all earlier bytes again. Within the same module a new
      // prefix is progress even while its byte count is below the old
      // high-water mark. Use the actual audited Range, bounded at 4096.
      const cells = bytes ? (probes.at(-1)?.cells || 0) : 0
      const offset = (Number(count[1]) * 4097 + cells) * 4097 + Number(bytes?.[1] || 0)
      return offset > previous && { offset, stage: [...current, cells] }
    }, position)
    const progress = await handle.jsonValue()
    await handle.dispose()
    if (progress.done) return
    position = progress.offset
    if (progress.stage[0] - lastSave >= 30000) {
      lastSave = progress.stage[0]
      report.cardProgress.push(progress.stage)
      console.log('WebKit card', ...progress.stage)
      writeFileSync(dir + '/webkit.json', JSON.stringify(report, null, 2))
    }
  }
}
try {
  const full = await open()
  await full.goto(url, { waitUntil: 'domcontentloaded' })
  await full.waitForFunction(() => stages.some(([, s]) => /[1-9]\d* \/ 98 modules/.test(s)) ||
    !!document.querySelector('.retry'))
  report.startup = await check(full)
  await capture(full, 'progress')
  assert.ok(report.startup.starts.some(([, , w]) => w === 129))
  assert.ok(report.startup.stages.some(([, s]) => /[1-9]\d* \/ 98 modules/.test(s)))
  await full.close()

  const records = readFileSync('dist/standard-dashboard/app.txt', 'utf8').split('\x1e')
  const bundle = [
    'root\x1freturn function() return Column { padding=12, Column { slot="cards" } } end',
    ...records.filter(r => r.startsWith('events/period\x1f') || r.startsWith('cards/a+'))
  ]
  assert.equal(bundle.length, 3)
  const page = await open()
  await page.route('**/app.txt*', route => route.fulfill({ contentType: 'text/plain', body: bundle.join('\x1e') }))
  await page.goto(url, { waitUntil: 'domcontentloaded' })
  await waitForCard(page)
  report.initial = await check(page)
  assert.ok(await page.evaluate(() => seen[0]?.runs?.some(r => r.text === '$1,250.00')))
  const before = await capture(page, 'revenue')
  await page.context().setOffline(true)
  // Unlike startup, callback layout is synchronous. The page cannot
  // service progress queries during this read. Log actual Range offsets
  // without changing their results and budget one measured card load.
  report.clickBudget = Math.max(300000, Math.ceil(report.initial.screens[0][0]))
  report.clickReads = []
  page.on('console', message => {
    if (!message.text().startsWith('Card offset ')) return
    report.clickReads.push(message.text())
    console.log(message.text())
    writeFileSync(dir + '/webkit.json', JSON.stringify(report, null, 2))
  })
  await page.evaluate(() => {
    const read = Range.prototype.getBoundingClientRect
    const start = performance.now()
    Range.prototype.getBoundingClientRect = function () {
      const result = read.call(this)
      if (this.startOffset % 32 === 0)
        console.log('Card offset ' + this.startOffset + ' at ' + Math.round(performance.now() - start))
      return result
    }
  })
  await page.mouse.click(100, 84)
  await page.waitForFunction(() => seen.length > 1, null, { timeout: report.clickBudget })
  report.clicked = await check(page)
  assert.ok(await page.evaluate(() => seen[1]?.runs?.some(r => r.text === '$1,111.11')))
  const after = await capture(page, 'revenue-clicked')
  let ink = 0, changed = 0
  for (let y = 60 * 2; y < 102 * 2; y++)
    for (let x = 32 * 2; x < 198 * 2; x++) {
      const i = 4 * (y * before.width + x)
      if (before.data[i] < 160) ink++
      if (Math.abs(before.data[i] - after.data[i]) > 50) changed++
    }
  report.amount = { ink, changed }
  console.log('WebKit', report.version, report.clicked.screens, report.amount)
  assert.ok(ink > 500 && changed > 400, 'Card amount must be painted and change after click')
} finally {
  writeFileSync(dir + '/webkit.json', JSON.stringify(report, null, 2))
  await browser.close()
}
