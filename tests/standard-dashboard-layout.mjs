// Test only: change raw Lua in one offline page and retain the actual
// buffers presented to the shaper. No synthetic placement data.
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { audit, instrument, fonts } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const dir = 'test-results/standard-dashboard/'
const url = await dashboardSite(process.argv[2])
const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const viewport = { width: 1367, height: 851 }
const page = await browser.newPage({ viewport, deviceScaleFactor: 1.25 })
const log = { viewport, frames: [], requests: [] }
try {
  await instrument(page)
  page.context().on('request', (r) => log.requests.push(r.url()))
  await page.goto(url)
  const key = (frame, k) => frame.targets.find((t) => t.key === k)
  async function check(name) {
    await page.waitForFunction(
      (count) => seen.length > count || document.querySelector('.retry'),
      log.frames.length,
      { timeout: 120000 }
    )
    const [frame, display] = await page.evaluate(() => [
      seen.at(-1),
      document.querySelector('main').textContent
    ])
    assert.ok(frame && !frame.error, frame?.error || display.slice(0, 200))
    writeFileSync(dir + name + '.txt', display)
    await page.screenshot({ path: dir + name + '.png' })
    log.frames.push({ name, ...frame })
    console.log(name, frame.width, frame.targets.length, frame.length, frame.at)
    return frame
  }
  const initial = await check('unseen')
  log.fonts = await fonts(page)
  assert.deepEqual(
    log.fonts.map((f) => f.familyName),
    ['Standard Lua UI']
  )
  const requests = log.requests.length
  await page.context().setOffline(true)
  const rows = readFileSync('dist/standard-dashboard/app.txt', 'utf8').split('\x1e')
  const a = rows.findIndex((r) => r.startsWith('cards/a+'))
  const b = rows.findIndex((r) => r.startsWith('cards/b+'))
  ;[rows[a], rows[b]] = [rows[b], rows[a]]
  rows.push(await legacyToggle(page))
  const program = rows
    .join('\x1e')
    .replace('Window("n",90)', 'Window("n",17)')
    .replace('grid="262", gap=16', 'grid="208", gap=21')
    .replace('Total Revenue', 'Annual revenue by subscription and service category')
    .replace('New Customers', 'Net')
    .replace('Text("Dec 30"), Text("232"), Text("179")', 'Text("Dec 30"), Text("0"), Text("0")')
    .replace('Text("Dec 31"), Text("355"), Text("261")', 'Text("Dec 31"), Text("1023"), Text("1023")')
    .replace('span = "w"', 'span = "t"')
  const paste = source => page.evaluate((value) => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', value)
    dispatchEvent(new ClipboardEvent('paste', { clipboardData }))
  }, source)
  await paste(program)
  const variant = await check('variant')
  assert.ok(key(initial, 'C').y > key(initial, 'A').y)
  assert.equal(key(variant, 'C').y, key(variant, 'A').y)
  assert.ok(key(initial, 'A').x < key(initial, 'B').x)
  assert.equal(key(variant, 'A').x - key(variant, 'B').x - key(variant, 'B').w, 21)
  assert.ok(variant.runs.some((r) => r.text === 'Net'))
  assert.ok(variant.runs.some((r) => r.text.startsWith('Annual revenue') && r.h > 20))
  assert.ok(variant.runs.some((r) => r.text.includes('Dec 15')))
  const w = key(variant, 'w')
  await page.mouse.click(w.x + 8, w.y + 8)
  const redirected = await check('redirected')
  assert.ok(redirected.runs.some((r) => r.text.includes('Dec 2')))
  // The same column field can be an index or a sequence of measures.
  // The final measure deliberately exceeds the scalar wire capacity.
  const record = (name, a, b, color, label) => `${name}\x1freturn function()
    return Row {port="data", Text("${name}"), Text("${a}"), Text("${b}"),
      Text("d"), Text("e"), Text("f"), Text("g"), Text("h"), Text("i"),
      Text("${color}"), Text("${label}") }
  end`
  await paste([
    `root\x1freturn function()
      return Column {
        Column {source="data", Row {column=11}, Row {column=10}},
        Row {source="match", Row {column=1}},
        Row {source="data", column=11, axis=76, Text("","small")},
        Row {source="data", summary="number", column="23", Text("")},
        Row {source="data", summary="number", column="23232", Text("")} }
    end`,
    record('first', 4, 7, 'red', 'North'),
    record('second', 3, 5, 'blue', 'South'),
    'pick\x1freturn function() return Row {port="match", source="data", selectBy="equal", column=10, tag="blue"} end'
  ].join('\x1e'))
  const columns = await check('columns')
  assert.deepEqual(columns.runs.map(r => r.text),
    ['North', 'red', 'South', 'blue', 'second', 'North', 'South', '19', '45'])
  // The slot with no definition is unreachable at the width actually
  // granted. Speculative expansion at the outer width would fail.
  const title = 'W'.repeat(32)
  await paste(`return function()
    return Row {
      Column {wide="1000", Text("${title}", "large")},
      Column {grow=1,
        Column {above="650", slot="absent"},
        Column {below="650", Text("Granted")} } }
  end`)
  const deferred = await check('deferred')
  assert.deepEqual(deferred.runs.map(r => r.text), [title, 'Granted'])
  assert.equal(deferred.runs[1].x, 1000)
  assert.equal(deferred.runs[1].w, 367)
  assert.equal(log.requests.length, requests)
  log.audit = await audit(page)
  const trace = await page.evaluate(() => ({
    probes,
    queries: [...queries.values()],
    advances: Object.fromEntries(widths)
  }))
  writeFileSync(dir + 'layout-inputs.json', JSON.stringify(trace))
  writeFileSync(dir + 'layout-frames.json', JSON.stringify(log, null, 2))
} finally {
  await browser.close()
}
