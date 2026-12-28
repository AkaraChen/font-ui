// WebKit can spend minutes inside a single module. Check the real startup
// first, then isolate the unchanged revenue card and action in a small root.
// The separate standard-dashboard-full.mjs test operates the entire page.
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
const report = {
  version: browser.version(), fullPage: 'not assessed', captures: [],
  startupProgress: [], cardProgress: [], reads: []
}
const save = () => writeFileSync(dir + '/webkit.json', JSON.stringify(report, null, 2))
async function open(phase) {
  const page = await browser.newPage({ viewport: { width: 393, height: 852 }, deviceScaleFactor: 2 })
  page.setDefaultTimeout(300000)
  page.on('pageerror', e => console.error(e))
  // Keep the last real measurement even if a single synchronous call
  // prevents the next progress poll. These samples never reset its timeout.
  page.on('console', message => {
    if (!message.text().startsWith('Read ')) return
    report.reads.push([phase, ...JSON.parse(message.text().slice(5))])
    save()
  })
  await page.addInitScript(() => {
    Object.defineProperty(globalThis, 'WebAssembly', { value: undefined, configurable: true })
    window.stages = []
    window.checkBatches = []
    addEventListener('presentation', ({ detail }) => {
      if (detail.pending) stages.push([Math.round(performance.now()), detail.message])
      if (detail.message?.startsWith('Checking font layout…\nBatch '))
        checkBatches.push(probes.filter(p => p.args && p.start === 129 && p.end === 130).length)
    })
  })
  await instrument(page)
  await page.addInitScript(() => {
    const read = Range.prototype.getBoundingClientRect
    let last = 0
    Range.prototype.getBoundingClientRect = function () {
      const rect = read.call(this)
      const now = Math.round(performance.now())
      if (now - last >= 20000) {
        console.log('Read ' + JSON.stringify([now, probes.length, queries.size, this.startOffset, rect.width]))
        last = now
      }
      return rect
    }
  })
  return page
}
async function check(page) {
  return {
    ...await audit(page),
    ...await page.evaluate(() => ({
      stages, checkBatches, screens: seen.map(s => [s.at, s.targets?.length, s.error]),
      starts: probes.map(p => [p.cells, p.fuel, p.start]),
      arguments: probes.filter(p => p.args)
    }))
  }
}
async function capture(page, label) {
  const file = 'webkit-' + label + '.png'
  const png = PNG.sync.read(await page.screenshot({ path: dir + '/' + file }))
  report.captures.push(file)
  if (label !== 'progress') {
    const { frame, text, indent, height, pitch, top } = await page.evaluate(() => {
      const main = document.querySelector('main'), style = getComputedStyle(main)
      return { frame:seen.at(-1), text:main.firstChild.data, indent:parseFloat(style.textIndent),
        height:parseFloat(style.height), pitch:parseFloat(style.lineHeight), top:main.getBoundingClientRect().top }
    })
    writeFileSync(dir+'/'+label+'.txt',text)
    writeFileSync(dir+'/'+label+'.json',JSON.stringify({frame,indent,height,pitch,top}))
  }
  return png
}
// A Range can cause WebKit to shape the entire module again for every
// byte. Apply the stall timeout to *progress*, not to the sum of those
// reads. Keep the latest byte and module counts if a runner stalls.
async function waitForLayout(page, phase) {
  let position = -1
  let lastSave = -Infinity
  for (;;) {
    const handle = await page.waitForFunction(({ previous, startup }) => {
      if (seen.length || document.querySelector('.retry')) return { done: true }
      if (startup && stages.some(([, s]) => /[1-9]\d* \/ 98 modules/.test(s))) return { done: true }
      const current = stages.at(-1)
      const count = current?.[1].match(/(\d+) \/ \d+ modules/)
      const layingOut = current?.[1].startsWith('Laying out the page')
      if (!count && !layingOut && !current?.[1].startsWith('Checking font layout')) return false
      const bytes = current[1].match(/Reading record · (\d+) bytes/)
      // The Latin reader doubles the prefix (64, 128, ... cells) and
      // validates all earlier bytes again. Within the same module a new
      // prefix is progress even while its byte count is below the old
      // high-water mark. Use the actual audited Range, bounded at 4096.
      const cells = bytes ? (probes.at(-1)?.cells || 0) : 0
      // The initial font check precedes module zero. Repeated notices
      // at the same offset must not extend the five-minute stall limit.
      // Scheduling uses real independent Lua argument frames both for
      // the initial font check and after the last source. Require an
      // observed end cell. Timers and layout status text do not count.
      const direct = probes.filter(p => p.args && p.start === 129 && p.end === 130).length
      const step = count ? 1 + Number(count[1]) : 0
      const offset = ((128 * direct + step) * 4097 + cells) * 4097 + Number(bytes?.[1] || 0)
      return offset > previous && { offset, stage: [...current, cells, direct] }
    }, { previous: position, startup: phase === 'startup' })
    const progress = await handle.jsonValue()
    await handle.dispose()
    if (progress.done) return
    position = progress.offset
    if (progress.stage[0] - lastSave >= 30000) {
      lastSave = progress.stage[0]
      report[phase + 'Progress'].push(progress.stage)
      console.log('WebKit ' + phase, ...progress.stage)
      save()
    }
  }
}
try {
  const records = readFileSync('dist/standard-dashboard/app.txt', 'utf8').split('\x1e')
  const full = await open('startup')
  await full.goto(url, { waitUntil: 'domcontentloaded' })
  await waitForLayout(full, 'startup')
  report.startup = await check(full)
  await capture(full, 'progress')
  save()
  assert.ok(report.startup.starts.some(([, , w]) => w === 129))
  assert.ok(report.startup.stages.some(([, s]) => /[1-9]\d* \/ 98 modules/.test(s)))
  const replies = report.startup.arguments.filter(p => p.end === 130)
  assert.ok(report.startup.checkBatches.some(n => n > 0 && n < replies.length),
    'No progress between startup Lua replies')
  // The startup probe also returns a valid record. Require the actual
  // root source and its terminator, including on the alternate cmap.
  report.root = await full.evaluate(source => {
    const run = probes.find(p => p.end === 130 && p.source.replace(
      /[\u0220-\u027e]/g, c => String.fromCharCode(c.charCodeAt(0) - 512)) === source)
    return run && {
      start: run.start, end: run.end, cells: run.cells, bytes: run.marks.length, last: run.marks.at(-1)
    }
  }, records[0].split('\x1f')[1])
  assert.ok(report.root?.start === 129 && report.root.last === 0, 'Missing complete root')
  save()
  await full.close()

  const bundle = [
    'root\x1freturn function() return Column { padding=12, Column { slot="cards" } } end',
    ...records.filter(r => r.startsWith('events/period\x1f') || r.startsWith('cards/a+'))
  ]
  assert.equal(bundle.length, 3)
  const page = await open('card')
  await page.route('**/app.txt*', route => route.fulfill({ contentType: 'text/plain', body: bundle.join('\x1e') }))
  await page.goto(url, { waitUntil: 'domcontentloaded' })
  await waitForLayout(page, 'card')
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
    save()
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
  save()
  assert.ok(await page.evaluate(() => seen[1]?.runs?.some(r => r.text === '$1,111.11')))
  const after = await capture(page, 'revenue-clicked')
  let ink = 0, changed = 0
  for (let y = 60 * 2; y < 102 * 2; y++)
    for (let x = 32 * 2; x < 198 * 2; x++) {
      const i = 4 * (y * before.width + x)
      if (before.data[i] < 160) ink++
      if (Math.abs(before.data[i] - after.data[i]) > 50) changed++
    }
  function regions({ width, data }) {
    function pixels(x0, y0, x1, y1, threshold=180) {
      let total = 0
      for (let y=2*y0; y<2*y1; y++)
        for (let x=2*x0; x<2*x1; x++)
          if (data[4*(y*width+x)] < threshold) total++
      return total
    }
    return {
      title:pixels(30,30,176,58), badge:pixels(280,30,364,63),
      trend:pixels(25,111,250,142), caption:pixels(25,144,260,173),
      top:pixels(40,9,355,15,250), bottom:pixels(40,185,355,193,250),
      gaps:pixels(20,56,260,60)+pixels(25,102,260,112)
    }
  }
  report.regions = [regions(before),regions(after)]
  report.amount = { ink, changed }
  console.log('WebKit', report.version, report.clicked.screens, report.amount)
  assert.ok(ink > 500 && changed > 400, 'Card amount must be painted and change after click')
  for (const r of report.regions) {
    assert.ok(r.title>400 && r.badge>200 && r.trend>800 && r.caption>600, JSON.stringify(r))
    assert.ok(r.gaps === 0 && r.top>500 && r.bottom>500, JSON.stringify(r))
  }
} finally {
  save()
  await browser.close()
}
