// Exercise the last painted frame while a real viewport change is shaping.
// Tab is a queue barrier: a missed click still produces a measurable result.
import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { audit, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const url = await dashboardSite(process.argv[2])
const dir = process.env.SHOTS || 'test-results/standard-dashboard/resize-input'
mkdirSync(dir, { recursive: true })
const browser = await chromium.launch({
  args: ['--js-flags=--jitless'],
  ignoreDefaultArgs: ['--hide-scrollbars']
})
const page = await browser.newPage({
  viewport: { width: 1440, height: 820 },
  hasTouch: true,
  deviceScaleFactor: 1
})
const log = { url, version: browser.version(), cases: [], requests: [], errors: [] }
const save = () => writeFileSync(dir + '/input.json', JSON.stringify(log, null, 2))
const settle = () =>
  page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))))
const read = () => page.evaluate(() => displayed)
const count = () => page.evaluate(() => seen.length)
const target = (f, key) => f.targets.find((t) => t.key === key)
const go = async (y) => {
  await page.evaluate((y) => scrollTo(0, y), y)
  await settle()
}
async function shot(name) {
  await settle()
  return page.screenshot({ path: dir + '/' + name + '.png' })
}
async function act(action) {
  const n = await count()
  await action()
  await page.waitForFunction((n) => seen.length > n, n, { timeout: 120000 })
  await settle()
  const f = await page.evaluate((n) => seen[n], n)
  assert.ok(!f.error, f.error)
  return f
}
const resize = (width) => page.setViewportSize({ width, height: 820 })
async function tap(key) {
  const [x, y] = await page.evaluate((key) => {
    const t = displayed.targets.find((t) => t.key === key)
    return [t.x + t.w / 2, t.y + t.h / 2 - scrollY]
  }, key)
  return act(() => page.mouse.click(x, y))
}
async function busy(width) {
  const n = await count()
  await resize(width)
  await page.waitForFunction((n) => seen.length > n || document.querySelector('main[aria-busy]'), n)
  assert.equal(await count(), n, 'Must dispatch before the resize commits')
  return n
}
async function record(name, n) {
  await shot(name)
  const result = await page.evaluate(
    (n) => ({
      inputs: events.filter((e) => e.n >= n),
      commits: seen.slice(n).map(({ route, focus, width, revision, at, error, targets }) => ({
        route,
        focus,
        width,
        revision,
        at,
        error,
        targets
      }))
    }),
    n
  )
  log.cases.push({ name, ...result })
  save()
  console.log(
    name,
    result.commits.map((c) => [c.width, c.route, c.focus, c.error])
  )
  return result
}
async function navigation(name, width, press) {
  const before = await read()
  assert.equal(before.width, 1425)
  assert.equal(before.route, '0')
  const n = await busy(width)
  await press(124, 200)
  const result = await barrier(name, n, '8')
  assert.equal(result.commits[0].width, width - 15)
  assert.deepEqual(target(result.commits[0], '2'), target(before, '2'))
  assert.deepEqual(
    result.inputs.map((e) => e.type),
    ['pointerdown', 'pointerup', 'click', 'keydown']
  )
  assert.ok(result.inputs.slice(0, 3).every((e) => e.busy && e.width === 1425 && e.n === n))
  assert.deepEqual(result.inputs[0].hit, target(before, '2'))
  assert.equal(result.inputs[3].key, 'Tab')
  // Check a separate idle click, then repeat from the same home screen.
  assert.equal((await tap('2')).route, '20')
  assert.equal((await tap('r')).route, '0')
  assert.equal((await act(() => resize(1440))).width, 1425)
  return result
}
async function barrier(name, n, key) {
  await page.keyboard.press('Tab')
  try {
    await page.waitForFunction(
      ({ n, key }) => seen.slice(n).some((f) => f.focus === key || f.error),
      { n, key },
      { timeout: 120000 }
    )
  } catch (error) {
    // Keep the actual press and focus sequence even on a missed barrier.
    await record(name, n)
    throw error
  }
  const result = await record(name, n)
  assert.ok(result.inputs.every((e) => e.trusted))
  assert.ok(result.commits.every((c) => !c.error))
  return result
}
async function home() {
  if ((await read()).focus) await act(() => page.keyboard.press('Escape'))
  assert.equal((await act(() => resize(1440))).width, 1425)
  await go(0)
}
async function pressAcrossResize() {
  // At this point B is still visible. A occupies its old centre-left
  // after reflow. End the press on the new frame without moving.
  const n = await busy(1270)
  await page.mouse.move(660, 140)
  await page.mouse.down()
  await page.waitForFunction((n) => seen.length > n, n)
  await page.mouse.up()
  const { inputs, commits } = await barrier('moved', n, 'C')
  const [down, up] = inputs
  assert.ok(down.busy && down.n === n)
  assert.equal(down.hit.key, 'B')
  assert.equal(up.hit.key, 'A')
  assert.equal(target(commits[0], 'B').generation, down.hit.generation)
  assert.deepEqual(
    commits.map((c) => c.focus),
    [undefined, 'B', 'C']
  )
  const labels = (await read()).runs.map((t) => t.text)
  assert.ok(labels.includes('1,543') && labels.includes('$1,250.00'))
  await tap('B')
  await home()
}
async function cancelAndGap() {
  const mouse = await page.context().newCDPSession(page)
  const dispatch = (type, x, y, buttons) =>
    mouse.send('Input.dispatchMouseEvent', {
      type, x, y, buttons,
      button: type === 'mouseMoved' ? 'none' : 'left',
      clickCount: type === 'mouseMoved' ? 0 : 1
    })
  const n = await busy(1301)
  // Send in order on one channel without waiting for six round trips
  // through the renderer. Both presses must land on the old frame.
  await Promise.all([
    dispatch('mouseMoved', 124, 200, 0),
    dispatch('mousePressed', 124, 200, 1),
    dispatch('mouseMoved', 124, 282, 1),
    dispatch('mouseReleased', 124, 282, 0),
    dispatch('mouseMoved', 551, 140, 0),
    dispatch('mousePressed', 551, 140, 1)
  ])
  // The gutter between A and B becomes part of A before release.
  await page.waitForFunction((n) => seen.length > n, n)
  await dispatch('mouseReleased', 551, 140, 0)
  await mouse.detach()
  const { inputs, commits } = await barrier('cancel-gap', n, '8')
  assert.deepEqual(inputs.map(e => e.type), [
    'pointerdown', 'pointerup', 'click', 'pointerdown', 'pointerup', 'click', 'keydown'
  ])
  const downs = inputs.filter((e) => e.type === 'pointerdown')
  assert.equal(downs.length, 2)
  assert.ok(downs.every((e) => e.busy && e.n === n))
  assert.equal(downs[0].hit.key, '2')
  assert.equal(inputs.find((e) => e.type === 'pointerup').hit.key, '4')
  assert.equal(downs[1].hit, undefined)
  assert.equal(inputs.findLast((e) => e.type === 'pointerup').hit.key, 'A')
  assert.deepEqual(
    commits.map((c) => [c.route, c.focus]),
    [
      ['0', undefined],
      ['0', '8']
    ]
  )
  await home()
}
async function disappear() {
  const n = await busy(710)
  await page.touchscreen.tap(124, 200)
  const { inputs, commits } = await barrier('gone', n, 'm')
  const down = inputs[0]
  assert.ok(down.busy && down.n === n && down.hit.key === '2')
  assert.equal(target(commits[0], '2'), undefined)
  assert.deepEqual(
    commits.map((c) => [c.route, c.focus]),
    [
      ['0', undefined],
      ['0', 'm']
    ]
  )
  await home()
  assert.notEqual(target(await read(), '2').generation, down.hit.generation)
}
async function scrollDuringResize() {
  // Start the scroll at the first yield. Two animation frames can include
  // the entire remaining resize, leaving us clicking the next layout.
  const n = await page.evaluate(() => {
    const main = document.querySelector('main')
    const observer = new MutationObserver(() => {
      if (!main.hasAttribute('aria-busy')) return
      observer.disconnect()
      window.scrollStarted = { n: seen.length, width: displayed.width, y: scrollY }
      scrollTo(0, 240)
    })
    observer.observe(main, { attributeFilter: ['aria-busy'] })
    return seen.length
  })
  await resize(1380)
  // Allow the application scroll handler to move the actual sticky range.
  await page.waitForFunction(() => {
    const main = document.querySelector('main')
    return window.scrollStarted && scrollY === 240 && main.style.translate.split(' ')[1] === '-240px'
  })
  await page.mouse.click(124, 200)
  const { inputs, commits } = await barrier('scrolled', n, '8')
  const down = inputs[0]
  assert.deepEqual(await page.evaluate(() => window.scrollStarted), { n, width: 1425, y: 0 })
  assert.equal(down.width, 1425)
  assert.ok(down.busy && down.n === n && down.hit.key === '2')
  assert.equal(commits[0].width, 1365)
  assert.equal(down.scrollY, 240)
  assert.equal(down.top, 240)
  assert.deepEqual(
    commits.map((c) => [c.route, c.focus]),
    [
      ['0', undefined],
      ['20', undefined],
      ['20', '8']
    ]
  )
  assert.equal(await page.evaluate(() => scrollY), 0)
  await tap('r')
  await home()
}
async function rollback(scheduling) {
  const n = await count()
  // Fail the Lua frame and the subsequent scope measurement separately.
  // Both are real reads from this same Text. No substitute widths.
  await page.evaluate(scheduling => {
    const read = Range.prototype.getBoundingClientRect
    Range.prototype.getBoundingClientRect = function () {
      const node = document.querySelector('main').firstChild
      if (this.startContainer === node && this.startOffset === 0 &&
          (scheduling ? node.data.includes('\u01b4') : node.data.includes('\u{f9101}'))) {
        Range.prototype.getBoundingClientRect = read
        throw Error('Interrupted resize measurement')
      }
      return read.call(this)
    }
  }, scheduling)
  await resize(scheduling ? 1363 : 1364)
  await page.waitForFunction((n) => seen.length > n, n)
  assert.match(
    await page.evaluate((n) => seen[n].error, n),
    scheduling ? /^frame \["1348"\] · Interrupted resize measurement$/ :
      /^Layout 1 \(1349,1349,.*\) Interrupted resize measurement$/
  )
  assert.equal((await read()).width, 1425)
  await shot(scheduling ? 'frame-rolled-back' : 'rolled-back')
  assert.equal(await count(), n + 1)
  await page.mouse.click(124, 200)
  await page.waitForFunction((n) => seen.length >= n + 3, n, { timeout: 120000 })
  const { inputs, commits } = await record(scheduling ? 'frame-recovered' : 'recovered', n)
  assert.ok(inputs[0].trusted && inputs[0].hit.key === '2' && !inputs[0].busy)
  assert.equal(inputs[0].width, 1425)
  assert.equal(inputs[0].innerWidth, scheduling ? 1363 : 1364)
  const width = scheduling ? 1348 : 1349
  assert.deepEqual(
    commits.slice(1).map((c) => [c.width, c.route]),
    [
      [width, '0'],
      [width, '20']
    ]
  )
  await tap('r')
  await home()
}
async function replaceSource() {
  const n = await busy(1320)
  await page.evaluate(
    (source) => {
      const clipboardData = new DataTransfer()
      clipboardData.setData('text/plain', source)
      dispatchEvent(new ClipboardEvent('paste', { clipboardData }))
    },
    readFileSync('standard/app.lua', 'utf8')
  )
  await page.mouse.click(350, 140)
  const { inputs, commits } = await barrier('replaced', n, 'A')
  assert.ok(inputs[0].busy && inputs[0].n === n && inputs[0].hit.key === 'A')
  assert.notEqual(target(commits[1], 'A').generation, inputs[0].hit.generation)
  assert.equal(commits.length, 3)
  assert.deepEqual(
    commits[2].targets.map((t) => t.label),
    ['Stars 0', 'Votes 0']
  )
  const after = await tap('A')
  assert.equal(target(after, 'A').label, 'Stars 1')
}
try {
  await instrument(page)
  page.on('pageerror', (e) => log.errors.push(e.message))
  await page.addInitScript(() => {
    window.events = []
    for (const type of ['pointerdown', 'pointerup', 'click', 'keydown']) {
      addEventListener(
        type,
        (e) => {
          const main = document.querySelector('main')
          const top =
            main.style.position === 'fixed' ? -(parseFloat(main.style.translate.split(' ')[1]) || 0) : scrollY
          const hit = displayed.targets.findLast(
            (t) =>
              e.clientX >= t.x &&
              e.clientX < t.x + t.w &&
              e.clientY + top >= t.y &&
              e.clientY + top < t.y + t.h
          )
          events.push({
            type,
            trusted: e.isTrusted,
            kind: e.pointerType,
            key: e.key,
            x: e.clientX,
            y: e.clientY,
            at: performance.now(),
            n: seen.length,
            width: displayed.width,
            innerWidth,
            scrollY,
            top,
            busy: main.hasAttribute('aria-busy'),
            hit: hit && { ...hit }
          })
        },
        true
      )
    }
  })
  await page.goto(url)
  await page.waitForFunction(() => window.displayed?.width === 1425, null, { timeout: 180000 })
  await page.context().setOffline(true)
  page.on('request', (r) => log.requests.push(r.url()))
  await go(240)
  for (const key of 'twci') await tap(key)
  const initial = await shot('selected')
  assert.equal((await tap('2')).route, '20')
  assert.equal((await tap('4')).route, '420')
  assert.equal((await tap('r')).route, '20')
  assert.equal((await tap('r')).route, '0')
  await go(240)
  assert.ok(initial.equals(await shot('back')))
  await go(0)
  log.start = await read()
  assert.ok(
    log.start.runs
      .map((t) => t.text)
      .join('')
      .includes('Dec 25 - Dec 31')
  )
  for (const key of 'ci') assert.ok(target(log.start, key).label.endsWith(', checked'))
  await shot('home')
  const mouse = await navigation('resize-click', 1370, (x, y) => page.mouse.click(x, y))
  const touch = await navigation('resize-touch', 1315, (x, y) => page.touchscreen.tap(x, y))
  assert.equal(mouse.inputs[0].kind, 'mouse')
  assert.equal(touch.inputs[0].kind, 'touch')
  for (const result of [mouse, touch])
    assert.deepEqual(
      result.commits.map((c) => [c.route, c.focus]),
      [
        ['0', undefined],
        ['20', undefined],
        ['20', '8']
      ]
    )
  await pressAcrossResize()
  await cancelAndGap()
  await disappear()
  await scrollDuringResize()
  await rollback(true)
  await rollback(false)
  await replaceSource()
  log.audit = await audit(page)
  assert.deepEqual(log.requests, [])
  assert.deepEqual(log.errors, [])
} finally {
  save()
  await browser.close()
}
