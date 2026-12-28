import assert from 'node:assert/strict'
import { mkdirSync, statSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { audit, instrument } from './standard-dashboard-audit.mjs'

const url = process.argv[2]
assert.ok(url?.endsWith('/'), 'Pass the static site URL with its trailing slash')
const dir = 'test-results/standard-dashboard/startup'
mkdirSync(dir, { recursive: true })
const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const record = { version: browser.version(), url, faults: [], ready: [] }
const options = {
  viewport: { width: 393, height: 852 },
  isMobile: true,
  hasTouch: true,
  deviceScaleFactor: 3
}
const shot = (page, name) => page.screenshot({ path: dir + '/' + name + '.png' })
const save = () => writeFileSync(dir + '/startup.json', JSON.stringify(record, null, 2))
async function open() {
  const page = await browser.newPage(options)
  await instrument(page)
  await page.addInitScript(() => {
    window.stages = []
    addEventListener('presentation', ({ detail }) => {
      if (detail.pending) stages.push([Math.round(performance.now()), detail.message])
    })
    const measure = Range.prototype.getBoundingClientRect
    Range.prototype.getBoundingClientRect = function () {
      const r = measure.call(this)
      window.firstWidth ||= [Math.round(performance.now()), r.width]
      return r
    }
  })
  return page
}
async function ready(page, name) {
  await page.waitForFunction(() => seen[0]?.targets?.length || !!document.querySelector('.retry'), null, {
    timeout: 120000
  })
  const state = await page.evaluate(() => ({
    stages,
    firstWidth,
    title: document.title,
    targets: seen[0]?.targets?.length,
    ms: seen[0]?.at,
    resources: performance.getEntriesByType('resource').map((e) => [e.name.split('/').pop(), e.transferSize]),
    paint: performance.getEntriesByName('first-contentful-paint')[0]?.startTime
  }))
  record.ready.push({ name, ...state })
  save()
  assert.equal(state.title, 'Dashboard · Ready')
  assert.equal(state.targets, 20)
  assert.equal(state.firstWidth[1], 129)
  assert.ok(state.stages.some(([, s]) => s.includes('98 / 98')))
  assert.ok(state.stages.some(([, s]) => s.includes('Preparing')))
  const versions = state.resources.map(([s]) => s.split('?v=')[1])
  assert.equal(versions.length, 12)
  assert.equal(new Set(versions).size, 1)
  assert.ok(versions[0])
  await shot(page, name)
  const { x, y, w, h } = await page.evaluate(() => seen[0].targets.find((t) => t.key === 'A'))
  await page.touchscreen.tap(x + w / 2, y + h / 2)
  await page.waitForFunction(() => seen.at(-1)?.runs?.some((r) => r.text === '$1,111.11'))
  await shot(page, name + '-tapped')
  record.ready.at(-1).audit = await audit(page)
  console.log(name, Math.round(state.ms), state.firstWidth)
  save()
}
try {
  for (const [label, file, expected] of [
    ['module', 'flow.mjs', /modules/],
    ['source', 'app.txt', /source/],
    ['schedule', 'schedule.txt', /source/],
    ['rejected', 'Standard.ttf', /font/],
    ['network', 'Standard.ttf', /font/],
    ['no-layout', 'Standard.ttf', /Layout 1/],
    ['no-GPOS', 'Standard.ttf', /Missing GPOS/],
    ['no-COLR', 'Standard.ttf', /Missing COLR/],
    ['syntax', 'app.txt', /OpenType/],
    ['precision', null, /Imprecise/]
  ]) {
    const page = await open()
    if (file)
      await page.route(
        '**/' + file + '*',
        (route) => {
          if (label === 'network') return route.abort()
          if (label === 'rejected') return route.fulfill({ body: 'broken font' })
          if (label.startsWith('no-'))
            return route.fulfill({ path: 'test-results/standard-dashboard/' + label + '.ttf' })
          if (label === 'syntax') return route.fulfill({ body: 'return function() return Row {' })
          return route.fulfill({ status: 503 })
        },
        { times: 1 }
      )
    else
      await page.addInitScript(() => {
        if (sessionStorage.getItem('injected')) return
        sessionStorage.setItem('injected', '1')
        const measure = Range.prototype.getBoundingClientRect
        Range.prototype.getBoundingClientRect = function () {
          const rect = measure.call(this)
          rect.width += 0.4
          return rect
        }
      })
    await page.goto(url)
    await page.waitForSelector('main.retry')
    const message = await page.locator('main').innerText()
    assert.match(message, expected)
    assert.match(message, /Enter to retry/)
    await shot(page, label)
    record.faults.push({ label, message, audit: await audit(page) })
    save()
    if (label === 'network' || label === 'precision') {
      await Promise.all([
        page.waitForEvent('domcontentloaded'),
        label === 'network' ? page.touchscreen.tap(130, 190) : page.keyboard.press('Enter')
      ])
      await ready(page, label + '-retry')
    }
    await page.close()
  }
  const page = await open()
  const session = await page.context().newCDPSession(page)
  await session.send('Network.enable')
  const throttle = (latency, rate) =>
    session.send('Network.emulateNetworkConditions', {
      offline: false,
      latency,
      downloadThroughput: rate,
      uploadThroughput: rate
    })
  // The evaluator and display share the same TTF. At this bandwidth
  // downloading it alone can exceed the normal 30 s interaction timeout.
  const rate = 256 * 1024
  const downloadMs = Math.ceil(1000 * statSync('dist/standard-dashboard/Standard.ttf').size / rate)
  await throttle(150, rate)
  await page.goto(url, { waitUntil: 'domcontentloaded' })
  await shot(page, 'opening')
  await page.waitForFunction(() => stages.some(([, s]) => s.includes('KiB')))
  await shot(page, 'downloading')
  await page.waitForFunction(() => stages.some(([, s]) => s.includes('Preparing')), null, {
    timeout: downloadMs + 30000
  })
  await shot(page, 'shaping')
  await ready(page, 'weak')
  await throttle(0, -1)
  for (const name of ['refresh', 'refresh-again']) {
    await page.reload()
    await ready(page, name)
  }
  await page.close()
} finally {
  save()
  await browser.close()
}
