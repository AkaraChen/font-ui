import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { mkdirSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'
import { audit, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const dir = process.env.SHOTS || 'test-results/standard-dashboard/scroll'
mkdirSync(dir, { recursive: true })
const url = await dashboardSite(process.argv[2])
const viewport = { width: 1450, height: 838 }
const browser = await chromium.launch({ channel: 'chromium', args: ['--js-flags=--jitless'] })
const page = await browser.newPage({ viewport, deviceScaleFactor: 2, hasTouch: true })
const cdp = await page.context().newCDPSession(page)
const log = { version: browser.version(), viewport, dpr: 2, motion: {}, actions: [], resizes: [], errors: [] }
page.on('pageerror', e => log.errors.push(e.message))
const settle = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
const at = () => page.evaluate(() => scrollY)
const frame = () => page.evaluate(() => displayed)
const target = (f, key) => f.targets.find(t => t.key === key)
const text = f => f.runs.map(r => r.text).join('')
async function shot(name) {
  await settle()
  return PNG.sync.read(await page.screenshot({ path: dir + '/' + name + '.png' }))
}
async function go(y) {
  await page.evaluate(y => scrollTo(0, y), y)
  await settle()
}
async function act(name, action, rotation) {
  const count = await page.evaluate(() => seen.length)
  await action()
  if (rotation) await waitForResize(count, rotation)
  else await page.waitForFunction(n => seen.length > n, count, { timeout: 10000 })
  const error = await page.evaluate(n => seen[n].error, count)
  assert.ok(!error, name + ' failed: ' + error)
  await settle()
  const f = await frame()
  log.actions.push({ name, route: f.route, scroll: await at(), focus: f.focus })
  return f
}
const key = k => act(k, () => page.keyboard.press(k))
// Rotation can reflow every module and chart. Keep a ten-second stall
// limit, extended only by new audited font reads, and bound total time.
async function waitForResize(count, rotation) {
  const start = performance.now()
  let previous = rotation.before
  for (;;) {
    const remaining = 60000 - (performance.now() - start)
    assert.ok(remaining > 0, 'Resize exceeded one minute')
    const handle = await page.waitForFunction(({ count, previous }) => {
      const reads = probes.length + queries.size + widths.size
      const committed = seen.length > count
      return (committed || reads > previous) && { reads, committed }
    }, { count, previous }, { timeout: Math.min(10000, remaining) })
    const { reads, committed } = await handle.jsonValue()
    await handle.dispose()
    rotation.samples.push({ ms: Math.round(performance.now() - start), reads, committed })
    if (committed) return
    previous = reads
  }
}
async function resize(width, height) {
  const before = await page.evaluate(() => probes.length + queries.size + widths.size)
  const rotation = { width, height, before, samples: [] }
  log.resizes.push(rotation)
  const f = await act(width + 'x' + height, () => page.setViewportSize({ width, height }), rotation)
  assert.equal(f.width, width)
  assert.equal(target(f, 'c').label, 'Cover page, unchecked')
  assert.equal(target(f, 'i').label, 'Table of contents, checked')
}
const press = (x, y, touch) => touch ? page.touchscreen.tap(x, y) : page.mouse.click(x, y)
const click = (x, y, touch = false) => act([touch ? 'tap' : 'click', x, y], () => press(x, y, touch))
async function tap(k, touch) {
  const t = target(await frame(), k)
  const y = t.y + t.h / 2 - await at()
  assert.ok(y > 0 && y < page.viewportSize().height, 'not on screen: ' + k)
  return click(t.x + t.w / 2, y, touch)
}
async function drag([x, y], [toX, toY]) {
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(toX, toY, { steps: 10 })
  await page.mouse.up()
}
function digest(png, left, right) {
  const hash = createHash('sha256')
  for (let y = 0; y < png.height; y++)
    hash.update(png.data.subarray(4 * (y * png.width + left), 4 * (y * png.width + right)))
  return hash.digest('hex')
}
function ink(png, x, y, w, h) {
  let count = 0
  for (let j = y; j < y + h; j++)
    for (let i = x; i < x + w; i++) if (png.data[4 * (j * png.width + i)] < 160) count++
  return count
}

// Capture compositor output, including old paint at new native offsets.
// An rAF or a screenshot after scrollend misses those intermediate frames.
async function motion(mode, touch) {
  const name = mode + (touch ? '-touch' : '-wheel')
  const rail = mode === 'open' ? 248 : 56
  const bottom = (await frame()).height - viewport.height
  const before = await page.evaluate(() => [probes.length, queries.size, widths.size])
  const film = [], acknowledgements = []
  function record({ data, metadata, sessionId }) {
    film.push({ png: Buffer.from(data, 'base64'), ...metadata })
    acknowledgements.push(cdp.send('Page.screencastFrameAck', { sessionId }))
  }
  cdp.on('Page.screencastFrame', record)
  await cdp.send('Page.startScreencast', { format: 'png', maxWidth: 1450, maxHeight: 838, everyNthFrame: 1 })
  await page.mouse.move(800, 500)
  for (const dir of [1, -1]) {
    const first = film.length
    if (touch) {
      const finger = (type, y) => cdp.send('Input.dispatchTouchEvent', {
        type, touchPoints: y ? [{ x: 800, y }] : []
      })
      const y = dir === 1 ? 750 : 50
      await finger('touchStart', y)
      for (let i = 1; i <= 9; i++) await finger('touchMove', y - dir * i * 60)
      await finger('touchEnd')
    } else {
      for (let i = 0; i < 7; i++) await page.mouse.wheel(0, dir * 76)
    }
    const end = dir === 1 ? bottom : 0
    await page.waitForFunction(y => scrollY === y, end)
    await settle()
    // CDP encodes PNGs asynchronously. The final image can arrive after
    // the page has settled, and an earlier frame may still be in flight.
    const signal = AbortSignal.timeout(10000)
    while (!film.slice(first).some(f => f.scrollOffsetY === end))
      await once(cdp, 'Page.screencastFrame', { signal })
  }
  await cdp.send('Page.stopScreencast')
  cdp.off('Page.screencastFrame', record)
  await Promise.all(acknowledgements)
  assert.deepEqual(await page.evaluate(() => [probes.length, queries.size, widths.size]), before)
  const rows = log.motion[name] = []
  const bodies = new Set()
  let reference
  for (const { png, timestamp, scrollOffsetY: y } of film.sort((a, b) => a.timestamp - b.timestamp)) {
    const image = PNG.sync.read(png)
    assert.equal(image.width, viewport.width)
    assert.equal(image.height, viewport.height)
    const hash = digest(image, 0, rail)
    reference ??= hash
    bodies.add(digest(image, rail + 1, image.width))
    rows.push({ ms: Math.round(1000 * (timestamp - film[0].timestamp)), y, rail: hash, bodies: bodies.size })
    if (hash !== reference || !y || y === bottom || bodies.size === 3 || process.env.SAVE_FILM)
      writeFileSync(dir + '/' + name + '-' + rows.length + '.png', png)
    assert.equal(hash, reference, name + ' rail changed in frame ' + rows.length)
    for (const [top, h] of [[0, 56], [150, 70], [766, 72]]) assert.ok(ink(image, 0, top, rail, h) > 15)
  }
  assert.ok(rows.some(r => r.y === bottom) && rows.at(-1).y === 0)
  assert.ok(bodies.size >= 5, name + ' body did not scroll through intermediate positions')
  console.log(name, rows.length, 'compositor frames,', bodies.size, 'body positions')
}

try {
  await instrument(page)
  await page.goto(url)
  await page.waitForFunction(() => !!window.displayed?.targets, null, { timeout: 120000 })
  await page.context().setOffline(true)
  await settle()
  log.modules = await page.evaluate(() => probes.filter(p => !p.event).length - 1)
  assert.equal(log.modules, 98)
  for (const mode of ['open', 'mini']) {
    const width = mode === 'open' ? 248 : 56
    const top = await shot(mode + '-top')
    assert.equal(top.width, 2900)
    const rail = digest(top, 0, 2 * width)
    await motion(mode, false)
    await motion(mode, true)
    for (const y of [304, 400, 460, 150]) {
      await go(y)
      const png = await shot(mode + '-' + y)
      assert.equal(await at(), y)
      assert.equal(digest(png, 0, 2 * width), rail)
      assert.notEqual(digest(png, 500, 2900), digest(top, 500, 2900))
      assert.equal(target(await frame(), '9').y, y + 766)
    }
    await go(0)
    await tap('s')
    assert.equal(target(await frame(), '2').x, mode === 'open' ? 6 : 9)
  }
  // The browser dispatches a click on the same main even if the pointer
  // left the pressed control. Neither end of the drag should activate.
  await go(460)
  const initial = await shot('drag-start')
  const commits = await page.evaluate(() => seen.length)
  for (const [name, from, to] of [
    ['analytics', [100, 200], [520, 508]],
    ['account-to-team', [100, 802], [105, 282]],
    ['row', [302, 310], [1000, 375]]
  ]) {
    await drag(from, to)
    const png = await shot('drag-' + name)
    const f = await frame()
    log.actions.push({ name, from, to, route: f.route, scroll: await at(), row: target(f, 'c')?.label })
    assert.equal(f.route, '0', name)
    assert.equal(await at(), 460, name)
    assert.ok(text(f).includes('0 of 10 selected'), name)
    assert.equal(await page.evaluate(() => seen.length), commits, name)
    assert.equal(digest(png, 0, png.width), digest(initial, 0, initial.width), name)
  }
  const slight = await act('small pointer movement', () => drag([302, 310], [305, 308]))
  assert.equal(target(slight, 'c').label, 'Cover page, checked')
  assert.equal(target(await tap('c'), 'c').label, 'Cover page, unchecked')
  await go(304)
  const selected = await click(1340, 22)
  assert.ok(text(selected).includes('Dec 25 - Dec 31'))
  await go(460)
  await click(302, 310)
  await click(302, 363, true)
  function preserved(f) {
    for (const value of ['Dec 25 - Dec 31', '2 of 10 selected']) assert.ok(text(f).includes(value))
    for (const k of 'ci') assert.ok(target(f, k).label.endsWith(', checked'))
  }
  preserved(await frame())
  const normal = await shot('selected')
  // Former account centre is now empty. Clicking it must not navigate.
  await page.mouse.click(100, 342)
  await settle()
  assert.equal((await frame()).route, '0')
  assert.equal((await click(100, 200)).route, '20')
  assert.equal(await at(), 0)
  assert.equal((await click(100, 282, true)).route, '420')
  await tap('r')
  preserved(await tap('r'))
  await shot('restored')
  await go(460)
  for (const k of '8012') {
    assert.equal((await key('Tab')).focus, k)
    assert.equal(await at(), 460)
  }
  const focused = await shot('focus')
  assert.notEqual(digest(focused, 0, 496), digest(normal, 0, 496))
  await go(304)
  assert.equal(digest(await shot('focus-moved'), 0, 496), digest(focused, 0, 496))
  assert.equal((await key('Enter')).route, '20')
  await tap('r')
  await go(460)
  assert.equal((await click(100, 802, true)).route, '90')
  await tap('r')
  await tap('s')
  await go(460)
  assert.equal((await click(28, 179, true)).route, '20')
  await tap('r')
  await go(460)
  assert.equal((await click(28, 802)).route, '90')
  await tap('r')
  await tap('s')
  // Press while the compositor is scrolling. Save the actual input
  // position and reject tests that only got there after scrollend.
  log.during = []
  for (const [y, route] of [[200, '20'], [802, '90']]) {
    await go(120)
    // Sample the commit count before starting the scroll. A second
    // round trip after movement can miss the entire gesture under load.
    const touch = y === 802
    const moved = await act([touch ? 'tap' : 'click', 100, y], async () => {
      // A time-based CSS scroll can finish in a single frame on a
      // busy runner. Drive a continuous native wheel gesture instead.
      // Require actual movement and record the trusted press in-page.
      await page.evaluate(() => {
        window.pressY = null
        addEventListener('pointerdown', e => {
          if (e.isTrusted) window.pressY = scrollY
        }, { once: true })
      })
      const scrolling = cdp.send('Input.synthesizeScrollGesture', {
        x: 800, y: 500, yDistance: -340, speed: 240,
        gestureSourceType: 'mouse', preventFling: true
      })
      await page.waitForFunction(() => scrollY > 120, null, { timeout: 10000 })
      await press(100, y, touch)
      await scrolling
    })
    assert.equal(moved.route, route)
    const position = await page.evaluate(() => pressY)
    log.during.push({ y, position, route })
    assert.ok(position > 120 && position < 460)
    await tap('r')
  }
  // The press belongs to the first checkbox even when the second row
  // moves under the pointer before release.
  await go(304)
  await page.mouse.move(302, 466)
  await page.mouse.down()
  await page.mouse.wheel(0, 53)
  await page.waitForFunction(() => scrollY === 357)
  const released = await act('release on second row', () => page.mouse.up())
  assert.equal(target(released, 'c').label, 'Cover page, unchecked')
  assert.equal(target(released, 'i').label, 'Table of contents, checked')
  const zoom = scale => act('zoom ' + scale, () =>
    cdp.send('Emulation.setPageScaleFactor', { pageScaleFactor: scale }))
  await zoom(1.25)
  await go(304)
  const visible = await page.evaluate(() => ({
    top: visualViewport.pageTop, height: visualViewport.height, scale: visualViewport.scale
  }))
  assert.equal(visible.scale, 1.25)
  assert.equal(target(await frame(), '8').y, visible.top)
  assert.equal(target(await frame(), '9').y + 72, Math.round(visible.height) + visible.top)
  const pinched = await shot('zoom')
  assert.ok(ink(pinched, 0, 0, 500, 140) > 400)
  assert.ok(ink(pinched, 0, pinched.height - 180, 500, 180) > 400)
  await zoom(1)
  await resize(844, 390)
  await go(9999)
  const short = await frame()
  assert.ok(target(short, '7').y + target(short, '7').h <= target(short, '9').y)
  assert.equal(target(short, '9').y + 72 - await at(), 390)
  await shot('short')
  assert.equal((await tap('9')).route[0], '9')
  await tap('r')
  await resize(390, 844)
  assert.ok(!target(await frame(), '2'))
  await tap('m', true)
  await go(9999)
  await shot('narrow')
  assert.equal((await click(28, 179, true)).route, '20')
  await tap('r', true)
  await resize(1450, 1600)
  assert.equal(await at(), 0)
  assert.equal((await frame()).height, 1600)
  assert.equal(target(await frame(), '9').y, 1528)
  await shot('tall')
  log.audit = await audit(page)
  assert.deepEqual(log.errors, [])
} finally {
  writeFileSync(dir + '/scroll.json', JSON.stringify(log, null, 2))
  await browser.close()
}
