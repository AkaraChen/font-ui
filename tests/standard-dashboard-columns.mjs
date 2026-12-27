// Drive the actual checkbox rectangles, including rows below a wrapped name.
import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { audit, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const entries = [
  ['c', 'Cover page', 'Cover', 'In progress', 8, 12, 'Eddie Lake'],
  ['i', 'Table of contents', 'Index', 'Done', 12, 15, 'Eddie Lake'],
  ['e', 'Executive summary', 'Narrative', 'Done', 18, 24, 'Mia Chen'],
  ['a', 'Technical approach', 'Technical', 'In progress', 25, 30, 'Jamik Tashpulatov'],
  ['d', 'Design', 'Narrative', 'In review', 14, 20, 'Mia Chen'],
  ['b', 'Capabilities', 'Overview', 'Done', 10, 12, 'Eddie Lake'],
  ['g', 'Integration with existing systems', 'Technical', 'In review', 36, 40, 'Jamik Tashpulatov'],
  ['h', 'Implementation schedule and milestones', 'Timeline', 'In progress', 16, 20, 'Mia Chen'],
  ['j', 'Pricing', 'Financial', 'Done', 6, 10, 'Eddie Lake'],
  ['k', 'Supporting documentation', 'Appendix', 'In review', 22, 28, 'Jamik Tashpulatov']
]
const dir = 'test-results/standard-dashboard/columns/'
mkdirSync(dir, { recursive: true })
const url = await dashboardSite(process.argv[2])
const browser = await chromium.launch({
  ignoreDefaultArgs: ['--hide-scrollbars'],
  args: ['--js-flags=--jitless']
})
const target = (f, key) => f.targets.find(t => t.key === key)
async function exercise(dpr) {
  const page = await browser.newPage({
    viewport: { width: 320, height: 844 }, deviceScaleFactor: dpr, hasTouch: true
  })
  const log = { url, dpr, version: browser.version(), requests: [], states: [], clicks: [] }
  await instrument(page)
  await page.goto(url)
  await page.waitForFunction(() => displayed?.width === 305, null, { timeout: 120000 })
  await page.context().setOffline(true)
  page.on('request', r => log.requests.push(r.url()))
  const latest = () => page.evaluate(() => displayed)
  const selected = new Set()
  const scroll = y => page.evaluate(async top => {
    scrollTo(0, top)
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    return scrollY
  }, y)
  async function tap(key) {
    const t = target(await latest(), key)
    assert.ok(t, 'Missing target ' + key)
    const top = await scroll(t.y - 100)
    // The sidebar moves independently of the document.
    const { x, y, w, h } = target(await latest(), key)
    const count = await page.evaluate(() => seen.length)
    const point = [x + w / 2, y + h / 2 - top]
    if (dpr === 3) await page.touchscreen.tap(...point)
    else await page.mouse.click(...point)
    await page.waitForFunction(n => seen.length > n, count)
    const frame = await page.evaluate(() => seen.at(-1))
    assert.ok(!frame.error, frame.error)
    log.clicks.push({ key, point, scroll: top, route: frame.route,
      checked: frame.targets.filter(t => t.label.endsWith(', checked')).map(t => t.key) })
    return frame
  }
  async function resize(width) {
    await page.evaluate(() => scrollTo(0, 0))
    await page.setViewportSize({ width, height: 844 })
    await page.waitForFunction(w => displayed.width === w - 15, width)
  }
  function check(frame, narrow = true) {
    const runs = frame.runs.filter(r => r.text !== 'X')
    const start = runs.findIndex(r => r.text === entries[0][1])
    assert.ok(start >= 0)
    const wraps = frame.width === 305 && !!target(frame, '2')
    if (narrow) assert.equal(runs.filter(r => r.text.startsWith('Reviewer: ')).length, 10)
    for (const [i, [key, name, kind, status, goal, limit, owner]] of entries.entries()) {
      const row = runs.slice(start + 6 * i, start + 6 * i + 6)
      const fields = narrow ? ['Target ' + goal, 'Limit ' + limit, 'Reviewer: ' + owner]
        : [String(goal), String(limit), owner]
      assert.deepEqual(row.map(r => r.text), [name, kind, status, ...fields])
      const hit = target(frame, key)
      assert.equal(hit.label, name + (selected.has(key) ? ', checked' : ', unchecked'))
      assert.deepEqual([hit.w, hit.h], [44, 44])
      if (!narrow) continue
      const [title, type, badge, left, right, reviewer] = row
      assert.ok(type.y >= title.y + title.h && badge.y >= title.y + title.h)
      assert.ok(left.y >= Math.max(type.y + type.h, badge.y + badge.h))
      assert.equal(left.y, right.y)
      assert.ok(left.x + left.w <= right.x)
      assert.equal(reviewer.y, left.y + left.h + 5)
      assert.equal(reviewer.h, wraps && owner === 'Jamik Tashpulatov' ? 36 : 18)
      const bottom = reviewer.y + reviewer.h
      assert.equal(runs[start + 6 * (i + 1)].y, bottom + 25)
      assert.ok(Math.abs(hit.y + hit.h / 2 - (title.y + bottom) / 2) <= 0.5)
      assert.ok(row.every(r => r.x >= hit.x + hit.w && r.x + r.w <= frame.width))
    }
  }
  for (const width of [320, 390]) {
    if (width === 390) await resize(width)
    for (const open of [false, true]) {
      if (open) await tap('m')
      const f = await latest()
      assert.equal(!!target(f, '2'), open)
      assert.equal(f.width, width - 15)
      check(f)
      const pitch = target(f, 'i').y - target(f, 'c').y
      assert.equal(pitch, width === 320 && open ? 143 : 118)
      assert.equal(f.height, width === 320 ? (open ? 2976 : 2568) : (open ? 2548 : 2528))
      const file = width + '-' + dpr + (open ? '-open' : '-closed')
      await scroll(target(f, 'c').y - 76)
      await page.screenshot({ path: dir + file + '.png' })
      log.states.push({ file, pitch, frame: f })
      for (const [key] of entries) {
        selected.add(key)
        check(await tap(key))
      }
      selected.clear()
      check(await tap('u'))
      console.log(file, f.height, pitch, '10 rows checked')
    }
    await tap('m')
  }
  for (const k of ['c', 'a']) {
    selected.add(k)
    check(await tap(k))
  }
  await resize(1440)
  check(await latest(), false)
  await tap('3')
  const filtered = await tap('x')
  const text = filtered.runs.map(r => r.text)
  for (const [, name, , status, goal, limit, owner] of entries) {
    const i = text.indexOf(name)
    if (status === 'Done') assert.equal(i, -1)
    else {
      assert.ok(i >= 0)
      assert.deepEqual(text.slice(i, i + 7), [name, status, owner, '/', String(goal), 'of', String(limit)])
    }
  }
  log.filtered = filtered
  check(await tap('0'), false)
  await resize(320)
  check(await latest())
  log.restored = await latest()
  log.audit = await audit(page)
  assert.deepEqual(log.requests, [])
  writeFileSync(dir + dpr + '.json', JSON.stringify(log, null, 2))
  await page.close()
}
try {
  for (const dpr of [2, 3]) await exercise(dpr)
} finally {
  await browser.close()
}
