// Exercise the Web entry and the browser compositor, including the frames
// *between* a tap and the settled screenshot. No synthetic Worker messages
// supply a scale, change scroll position on navigation or supply pixels.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { mkdirSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { action, command, coordinator, launch } from './shaper-driver.mjs'

const out = 'test-results/shaper/surface/'
mkdirSync(out, { recursive: true })
const portrait = { width: 390, height: 844 }
const { page, server, url, browser, requests, errors } = await launch(portrait,
  { deviceScaleFactor: 3, isMobile: true, hasTouch: true })
const session = await page.context().newCDPSession(page)
const frames = [], dimensions = []
let tape = ''

async function ready() {
  await page.waitForFunction(t => window.state?.tape === t && !state.busy && !state.error, tape)
  await page.evaluate(async () => {
    for (let i = 0; i < 4; i++) await new Promise(requestAnimationFrame)
  })
}

async function checkSize(width, height, scale) {
  await page.waitForFunction(([w, d]) => {
    const canvas = document.querySelector('canvas')
    return canvas.width === Math.round(w * d) && canvas.offsetWidth === w
  }, [width, scale], { timeout: 5000 })
  await ready()
  const size = await page.evaluate(() => {
    const c = document.querySelector('canvas')
    return { view: [innerWidth, innerHeight, visualViewport.scale], logical: [c.offsetWidth, c.offsetHeight],
      pixels: [c.width, c.height], scrollWidth: document.documentElement.scrollWidth, dpr: devicePixelRatio }
  })
  assert.deepEqual(size.view, [width, height, 1])
  assert.equal(size.dpr, scale)
  assert.equal(size.scrollWidth, width)
  assert.deepEqual(size.pixels, size.logical.map(n => Math.round(n * scale)))
  assert.deepEqual(await coordinator(page).evaluate(() => self.transform), [scale, 0, 0, scale, 0, 0])
  dimensions.push(size)
}

// Record actual composited pixels. Do not use page.screenshot() while
// recording: a capture at device resolution can itself change the stream.
session.on('Page.screencastFrame', ({ sessionId, data, metadata }) => {
  session.send('Page.screencastFrameAck', { sessionId }).catch(() => {})
  const png = Buffer.from(data, 'base64')
  const file = 'frame-' + frames.length + '.png'
  writeFileSync(out + file, png)
  const hash = createHash('sha256').update(PNG.sync.read(png).data).digest('hex')
  frames.push({ file, hash, y: metadata.scrollOffsetY, time: metadata.timestamp })
})

async function move(label, y, operation) {
  const offset = frames.length
  const previous = frames.at(-1)
  await operation()
  await ready()
  if (frames.length === offset) {
    await once(session, 'Page.screencastFrame', { signal: AbortSignal.timeout(5000) })
  }
  const next = frames.at(-1)
  assert.equal(next.y, y, label)
  assert.notEqual(next.hash, previous.hash, label)
  let changed = false
  for (const frame of frames.slice(offset)) {
    if (frame.hash !== previous.hash) changed = true
    const expected = changed ? next : previous
    assert.deepEqual([frame.hash, frame.y], [expected.hash, expected.y], label + ' ' + frame.file)
  }
  console.log(label, next.file, next.y, next.hash.slice(0, 12))
  return next.hash
}

async function tap(key) {
  tape += key
  return move(tape, 0, () => action(page, key, true))
}

try {
  await page.goto(url)
  await ready()
  const loaded = requests.length
  await page.context().setOffline(true)
  await checkSize(390, 844, 3)
  assert.deepEqual(dimensions[0].logical, [390, 2497])
  const initial = await page.evaluate(() => window.state.boxes)
  const draws = await coordinator(page).evaluate(() => self.draws)
  for (const deviceScaleFactor of [2, 1.25, 1, 2.625, 3]) {
    await session.send('Emulation.setDeviceMetricsOverride', { ...portrait, mobile: true, deviceScaleFactor })
    await checkSize(390, 844, deviceScaleFactor)
    assert.deepEqual(await page.evaluate(() => window.state.boxes), initial)
    assert.deepEqual(await coordinator(page).evaluate(() => self.draws), draws)
  }
  for (const [width, height] of [[844, 390], [390, 844]]) {
    await session.send('Emulation.setDeviceMetricsOverride', { width, height, mobile: true, deviceScaleFactor: 3 })
    await checkSize(width, height, 3)
  }
  assert.deepEqual(await page.evaluate(() => window.state.boxes), initial)
  const first = once(session, 'Page.screencastFrame', { signal: AbortSignal.timeout(5000) })
  await session.send('Page.startScreencast', { format: 'png', everyNthFrame: 1 })
  await first
  await tap('m')
  const team = await tap('4')
  const dashboard = await tap('0')
  await move('scroll Dashboard', 255, () => page.evaluate(() => scrollTo(0, 255)))
  const library = await tap('5')
  await move('scroll Data Library', 70, () => page.evaluate(() => scrollTo(0, 70)))
  const analytics = await tap('2')
  assert.equal(await tap('r'), library)
  assert.equal(await tap('r'), dashboard)

  // Keep the first response pending through the second tap. Only the
  // final page should appear, with both actions in the navigation stack.
  await command(page, 'hold')
  tape += '24'
  const burst = await move('rapid navigation', 0, async () => {
    await action(page, '2', true)
    await page.waitForFunction(() => window.release)
    await action(page, '4', true)
    await page.waitForFunction(() => window.hits.at(-1).row === '4')
    await page.evaluate(() => window.release())
  })
  assert.equal(burst, team)
  assert.equal(await tap('r'), analytics)
  assert.equal(await tap('r'), dashboard)
  await session.send('Page.stopScreencast')

  for (const key of 'wci24rr') {
    await action(page, key, true)
    tape += key
    await ready()
  }
  const labels = await page.evaluate(() => Object.fromEntries(state.boxes.map(b => [b.key, b.label])))
  assert.match(labels.w, /selected, Dec 25 - Dec 31/)
  assert.equal(labels.u, 'All documents, 2 of 10 selected, mixed')
  assert.equal(labels.c, 'Cover page, checked')
  assert.equal(labels.i, 'Table of contents, checked')
  const previous = await page.evaluate(() => {
    scrollTo(0, document.documentElement.scrollHeight)
    return state.focus
  })
  await page.keyboard.press('Tab')
  await page.waitForFunction(key => window.state.focus && state.focus !== key, previous)
  assert.ok(await page.evaluate(() => {
    const box = state.boxes.find(b => b.key === state.focus)
    return box.y >= scrollY && box.y + box.height <= scrollY + innerHeight
  }))
  assert.equal(requests.length, loaded)
  assert.deepEqual(errors, [])
} finally {
  writeFileSync(out + 'summary.json', JSON.stringify({ browser: browser.version(), dimensions, frames }, null, 2))
  server?.kill()
  await browser.close()
}
