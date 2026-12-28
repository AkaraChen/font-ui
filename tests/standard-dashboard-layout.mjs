// Test only: change raw Lua in one offline page and retain the actual
// buffers presented to the shaper. No synthetic placement data.
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { audit, instrument, legacyToggle, fonts } from './standard-dashboard-audit.mjs'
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

  // Install a new route using only the documented plain Lua records.
  // No host code or font can be fetched after the initial load.
  const lua = file => readFileSync('standard/dashboard/' + file + '.lua','utf8')
  const module = (name, ...paths) => name + '\x1f' + paths.map(lua).join('\n')
  const review = readFileSync('dist/standard-dashboard/app.txt','utf8').split('\x1e')
    .map(r => r.startsWith('events/router+events/back\x1f')
      ? module('review/back','examples/review/back') : r)
  review.push(
    module('review/open','lua/events/router','examples/review/open'),
    module('review/link','examples/review/link','lua/nav/link'),
    module('review/page','lua/framework/view','examples/review/page')
  )
  const changed = review.join('\x1e')
    .replace('Window("n",90)', 'Window("n",13)')
    .replace('days = "n", 90','days = "n", 13')
    .replace('tonumber(total) // tonumber(count)', '(tonumber(total) + tonumber(count) - 1) // tonumber(count)')
    .replace('Daily average','Daily ceiling')
    .replaceAll('curve=1, guides=5', 'curve=2, guides=3')
    .replaceAll('Path(1,height,1,-1), Path(0,height,1,-1)', 'Path(0,height,1,-1), Path(1,height,1,-1)')
  writeFileSync(dir + 'review-bundle.txt',changed)
  await paste(changed)
  let current = await check('thirteen')
  assert.ok(current.runs.some(r => r.text === 'Dec 19'))
  assert.ok(current.runs.some(r => r.text === 'Last 13 days'))
  async function tap(k, name) {
    const t = key(current,k)
    assert.ok(t && t.y+t.h <= viewport.height,k)
    await page.mouse.click(t.x+t.w/2,t.y+t.h/2)
    current = await check(name)
    return current.runs.map(r => r.text)
  }
  await tap('5','documents')
  await tap('c','first-choice')
  await tap('i','second-choice')
  await tap('r','return-home')
  const analytics = await tap('2','ceiling')
  assert.equal(analytics[analytics.indexOf('Daily ceiling')+1], '483') // ceil(6275 / 13)
  const totals = await tap('V','review')
  assert.equal(current.route,'V20')
  assert.deepEqual(totals.slice(-6), ['7','20 of 27','Cover page','Eddie Lake','Table of contents','Eddie Lake'])
  await tap('r','exit-review')
  assert.equal(current.route,'0')
  assert.ok(key(current,'c').label.endsWith(', checked'))
  assert.ok(key(current,'i').label.endsWith(', checked'))
  assert.ok(!key(current,'r'))
  await tap('5','edit')
  await tap('c','uncheck')
  assert.deepEqual((await tap('V','review-one')).slice(-4), ['3','12 of 15','Table of contents','Eddie Lake'])
  // Rebind paths without changing any samples, styles or layer order.
  // Leave the page offline and change only Lua for all three policies.
  const invert = changed.replaceAll('Trace(1,1,curve), Trace(0,0,curve)',
    'Trace(0,1,curve), Trace(1,0,curve)')
  await paste(invert)
  current = await check('rebound')
  const original = log.frames.find(f => f.name === 'thirteen')
  assert.deepEqual(current.runs,original.runs)
  assert.notEqual(readFileSync(dir+'thirteen.txt','utf8'),readFileSync(dir+'rebound.txt','utf8'))
  // The same points can represent an independent series rather than a
  // cumulative one. No data, paint order, path type or label changes.
  const separate = changed.replaceAll('Level("23",','Level("3",')
  await paste(separate)
  const comparison = await check('separate')
  assert.deepEqual(comparison.runs,original.runs)
  assert.notEqual(readFileSync(dir+'thirteen.txt','utf8'),readFileSync(dir+'separate.txt','utf8'))
  const weighted = separate.replace('extra=0','extra=1')
    .replace('local index = 1','local index = 2')
  await paste(weighted)
  const asymmetric = await check('weighted')
  const leftCard = key(asymmetric,'A'), rightCard = key(asymmetric,'B')
  assert.equal(rightCard.x-leftCard.x-leftCard.w,16)
  assert.ok(rightCard.w > 2*leftCard.w)
  assert.equal(rightCard.x+rightCard.w,key(original,'B').x+key(original,'B').w)
  const labels = asymmetric.runs.map(r=>r.text)
  assert.equal(labels[labels.indexOf('Total Visitors')+1],'Dec 20')
  assert.ok(key(asymmetric,'w').label.includes('7 days'))
  const rotated = invert.replace('inset=slot','inset=cols+1-slot')
    .replace('Range(stop - days + 1, stop)',
      'Range(stop - days + 2, stop), Range(stop - days + 1, stop - days + 1)')
    .replaceAll('for i = 1, #keys do','for pos = 1, #keys do local i = #keys + 1 - pos')
  writeFileSync(dir+'tracks-bundle.txt',rotated)
  await paste(rotated)
  current = await check('rotated')
  assert.equal(key(current,'A').x,key(original,'B').x)
  assert.equal(key(current,'B').x,key(original,'A').x)
  assert.equal(key(current,'A').w,key(original,'B').w)
  const dates = current.runs.map(r=>r.text)
  const heading = dates.indexOf('Total Visitors')
  assert.deepEqual(dates.slice(heading+1,heading+4), ['Dec 20',' - ','Dec 19'])
  assert.ok((await tap('A','rebound-click')).includes('$1,111.11'))
  await tap('5','rotated-docs')
  await tap('c','rotated-first')
  await tap('i','rotated-second')
  assert.deepEqual((await tap('V','rotated-report')).slice(-6),
    ['7','20 of 27','Table of contents','Eddie Lake','Cover page','Eddie Lake'])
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
  const args = trace.probes.filter(r => r.args)
  assert.ok(args.some(r => r.source.includes('local function Line(') && r.args.length === 7))
  assert.ok(args.some(r => r.source.includes('local function Review(') && r.args.join() === '20,27,1367'))
  assert.ok(args.some(r => r.args.join() === 'V20,r'))
  assert.ok(args.some(r => r.args[0] === 'stroke' && r.source.includes('Path(0,height,1,-1), Path(1,height,1,-1)')))
  assert.ok(args.some(r => r.source.includes('inset=cols+1-slot') && r.args.join() === 'assign,4,2'))
  assert.ok(args.some(r => r.source.includes('Trace(0,1,curve)') && r.args[0] === 'paths'))
  assert.ok(args.some(r => r.source.includes('Range(stop - days + 2') && r.args[1] === '92'))
  assert.ok(args.some(r => r.source.includes('#keys + 1 - pos') && r.args[1] === 'ic'))
  writeFileSync(dir + 'layout-inputs.json', JSON.stringify(trace))
  writeFileSync(dir + 'layout-frames.json', JSON.stringify(log, null, 2))
} finally {
  await browser.close()
}
