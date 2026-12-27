// Check the text the browser actually painted, including interrupted input.
import { instrument, audit } from './standard-dashboard-audit.mjs'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'

export async function recovery(browser, url, dir) {
  const cases = []
  async function open(chrome, width, height) {
    const page = await chrome.newPage({ viewport: { width, height } })
    const record = { width, height, samples: [], requests: [] }
    cases.push(record)
    await instrument(page)
    await page.addInitScript(() => {
      window.rejectNext = () => {
        const clipboardData = new DataTransfer()
        clipboardData.setData('text/plain', 'return function() return Row {')
        dispatchEvent(new ClipboardEvent('paste', { clipboardData }))
      }
    })
    await page.goto(url)
    await page.waitForFunction(() => seen.at(-1)?.width === document.documentElement.clientWidth, null, {
      timeout: 120000
    })
    page.context().on('request', (r) => record.requests.push(r.url()))
    await page.context().setOffline(true)
    const target = (f, k) => f.targets.find((t) => t.key === k)
    const latest = () => page.evaluate(() => seen.findLast((f) => !f.error))
    async function act(action, fail = false) {
      const n = await page.evaluate(() => seen.length)
      await action()
      await page.waitForFunction((n) => seen.length >= n, n + (fail ? 2 : 1))
      const [ok, end] = await page.evaluate((n) => [seen[n], seen.at(-1)], n)
      assert.ok(!ok.error)
      if (fail) {
        assert.match(end.error, /Incomplete OpenType/)
        assert.ok(end.revision > ok.revision)
      }
      return latest()
    }
    async function tap(k, fail = false) {
      const { x, y, w, h } = target(await latest(), k)
      const scroll = await page.evaluate(() => scrollY)
      if (fail) await page.evaluate(() => addEventListener('click', rejectNext, { once: true }))
      return act(() => page.mouse.click(x + w / 2, y + h / 2 - scroll), fail)
    }
    async function shot(name) {
      await page.evaluate(
        () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      )
      const file = name + '.png'
      // Chromium can temporarily hide the scrollbar during full-page capture.
      const sample = await page.evaluate(() => ({
        scroll: scrollY,
        width: document.querySelector('main').offsetWidth,
        doc: document.documentElement.scrollWidth,
        route: seen.findLast((f) => !f.error).route
      }))
      const png = await page.screenshot({ fullPage: true, path: dir + file })
      sample.file = file
      sample.sha256 = createHash('sha256').update(png).digest('hex')
      record.samples.push(sample)
      assert.equal(sample.width, (await latest()).width)
      return sample
    }
    async function close() {
      record.events = await page.evaluate(() => seen)
      assert.deepEqual(record.requests, [])
      record.audit = await audit(page)
      await page.close()
    }
    return { page, target, latest, act, tap, shot, close }
  }
  {
    const { page, target, latest, act, tap, shot, close } = await open(browser, 1440, 900)
    const first = await shot('busy-home')
    const old = target(await latest(), 'B')
    const busy = await tap('2', true)
    assert.equal(busy.route, '20')
    assert.ok(!target(busy, 'B') && !busy.focus)
    const shown = await shot('busy-recovered')
    assert.notEqual(first.sha256, shown.sha256)
    // Click a blank area that used to belong to B. No focus or event
    // should survive the navigation, even before another repaint.
    await page.mouse.click(old.x + old.w / 2, old.y + 10)
    await page.keyboard.press('Enter')
    assert.equal((await tap('r')).route, '0')
    assert.equal((await shot('busy-back')).sha256, first.sha256)
    const repeated = await tap('2')
    assert.deepEqual(repeated.runs, busy.runs, 'reused quotient digits must remain in wire order')
    assert.equal((await shot('busy-control')).sha256, shown.sha256)
    await tap('r')
    const focus = await act(() => page.keyboard.press('Tab'))
    await page.evaluate(() => addEventListener('resize', rejectNext, { once: true }))
    const resized = await act(() => page.setViewportSize({ width: 1280, height: 820 }), true)
    assert.equal(resized.focus, focus.focus)
    assert.equal(resized.width, 1280)
    const resizedShot = await shot('resize-recovered')
    await act(() => page.setViewportSize({ width: 1440, height: 900 }))
    await act(() => page.setViewportSize({ width: 1280, height: 820 }))
    assert.equal((await shot('resize-control')).sha256, resizedShot.sha256)
    assert.equal(
      (await tap('B')).runs.some((r) => r.text === '1,543'),
      true
    )
    // A scroll-to-top effect attached to a superseded frame must survive.
    await act(() => page.keyboard.press('r'))
    for (let i = 0; i < 4; i++) await act(() => page.keyboard.press('Tab'))
    assert.equal((await latest()).focus, '2')
    await page.evaluate(() => {
      scrollTo(0, 400)
      addEventListener('keydown', rejectNext, { once: true })
    })
    assert.ok(await page.evaluate(() => scrollY > 0))
    assert.equal((await act(() => page.keyboard.press('Enter'), true)).route, '20')
    assert.equal((await shot('busy-scrolled')).scroll, 0)
    await close()
  }
  const visible = await chromium.launch({
    ignoreDefaultArgs: ['--hide-scrollbars'],
    args: ['--js-flags=--jitless']
  })
  try {
    const { page, target, act, tap, shot, close } = await open(visible, 320, 844)
    await tap('m')
    await tap('2')
    const f = await tap('0')
    assert.equal(f.route, '020')
    assert.equal(f.width, 305)
    const card = target(f, 'A')
    const run = (s) => f.runs.find((r) => r.text === s)
    const title = run('Dashboard')
    assert.ok(title.x + title.w + 4 <= target(f, 'r').x)
    for (const s of ['Desktop', 'Mobile', '25,210', '20,514']) {
      const label = run(s)
      assert.ok(label.x >= card.x + 14 && label.x + label.w <= card.x + card.w - 14)
    }
    for (const t of f.targets)
      for (const r of f.runs) {
        if (r.x + r.w <= t.x || r.x >= t.x + t.w || r.y + r.h <= t.y || r.y >= t.y + t.h) continue
        assert.ok(
          r.x >= t.x && r.x + r.w <= t.x + t.w && r.y >= t.y && r.y + r.h <= t.y + t.h,
          JSON.stringify([r, t])
        )
      }
    assert.deepEqual(
      await page.evaluate(() => [
        document.documentElement.clientWidth,
        document.querySelector('main').getBoundingClientRect().right,
        scrollX
      ]),
      [305, 305, 0]
    )
    await page.screenshot({ path: dir + 'scrollbar-header.png' })
    // A native scrollbar jump can exceed one viewport. Audit the
    // intervening compositor frames as well as the settled legend.
    const frames = []
    const session = await page.context().newCDPSession(page)
    session.on('Page.screencastFrame', ({sessionId, data, metadata}) => {
      session.send('Page.screencastFrameAck', {sessionId}).catch(() => {})
      const {width, data:pixels} = PNG.sync.read(Buffer.from(data, 'base64'))
      let ink = 0
      for (let i=0; i<pixels.length; i+=4)
        if ((i/4) % width < 305 && pixels[i] < 156) ink++
      frames.push({ y:metadata.scrollOffsetY, ink })
    })
    await session.send('Page.startScreencast', {format:'png', everyNthFrame:1})
    const jump = y => page.evaluate(top => {
      scrollTo(0, top)
      return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    }, y)
    const top = run('Total Visitors').y - 32
    assert.ok(top > 844)
    for (let i=0; i<6; i++) {
      await jump(top)
      if (!i) await page.screenshot({path:dir+'scrollbar-legend.png'})
      await jump(0)
    }
    await session.send('Page.stopScreencast')
    await session.detach()
    writeFileSync(dir+'scrollbar-jumps.json', JSON.stringify(frames))
    assert.ok(frames.some(f => f.y === top) && frames.some(f => f.y === 0))
    assert.ok(frames.every(f => f.ink > 1000), JSON.stringify(frames))
    await shot('scrollbar-305')
    assert.equal((await tap('r')).route, '20')
    assert.equal((await tap('r')).route, '0')
    await act(() => page.setViewportSize({ width: 390, height: 844 }))
    await page.waitForFunction(() => displayed?.width === document.documentElement.clientWidth)
    const wideFrame = await tap('B')
    assert.ok(wideFrame.runs.some(run => run.text === '1,543'))
    const wide = await shot('scrollbar-375')
    assert.equal(wide.width, 375)
    assert.equal(wide.doc, 375)
    assert.equal(wide.route, '0')
    await close()
  } finally {
    await visible.close()
  }
  writeFileSync(dir + 'recovery.json', JSON.stringify(cases, null, 2))
}
