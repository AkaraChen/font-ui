import assert from 'node:assert/strict'
import { chromium, firefox, webkit } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const url = await dashboardSite(process.argv[2])
const dir = process.env.SHOTS || 'test-results/paint'
mkdirSync(dir, { recursive: true })
const mobile = !!process.env.MOBILE
const viewport = mobile ? { width: 393, height: 852 } : { width: 1447, height: 838 }
const dpr = Number(process.env.DPR) || (mobile ? 3 : 2)
async function exercise(name, type) {
  const options = type === chromium ? { args: ['--js-flags=--jitless'], channel: 'chromium' } : {}
  if (process.env.CHROME && type === chromium) {
    delete options.channel
    options.executablePath = process.env.CHROME
  }
  if (process.env.WK && type === webkit) options.executablePath = process.env.WK
  if (name === 'software') options.args.push('--disable-gpu')
  if (name === 'chrome') options.channel = 'chrome'
  const browser = await type.launch(options)
  if (type === chromium) {
    const session = await browser.newBrowserCDPSession()
    const { gpu } = await session.send('SystemInfo.getInfo')
    options.renderer = gpu.auxAttributes.glRenderer
    options.raster = gpu.featureStatus.rasterization
    console.log(name, options.renderer, options.raster)
    await session.detach()
  }
  const report = {
    engine: name,
    version: browser.version(),
    viewport,
    dpr,
    renderer: options.renderer,
    raster: options.raster,
    log: [],
    captures: []
  }
  console.log(name, browser.version())
  const page = await browser.newPage({
    viewport,
    deviceScaleFactor: dpr,
    hasTouch: mobile,
    isMobile: mobile && type !== firefox
  })
  page.on('console', (m) => {
    if (m.text().startsWith('progress')) console.log(name, m.text().replaceAll('\n', ' '))
    else report.log.push(m.text().slice(0, 300))
  })
  page.on('pageerror', (e) => report.log.push(e.message))
  await page.addInitScript(() => {
    Object.defineProperty(globalThis, 'WebAssembly', { value: undefined, configurable: true })
    window.paint = { stages: [], screens: [] }
    const milestones = new Set()
    const now = () => Math.round(performance.now())
    const rect = Range.prototype.getBoundingClientRect
    Range.prototype.getBoundingClientRect = function () {
      const r = rect.call(this)
      if (!paint.cell) paint.cell = [now(), r.width]
      return r
    }
    const load = FontFace.prototype.load
    FontFace.prototype.load = function () {
      return load.call(this).then((face) => {
        paint.font = [now(), face.status]
        return face
      })
    }
    addEventListener('presentation', ({ detail: d }) => {
      if (d.pending) {
        const label = document.querySelector('main').textContent.slice(0, 300)
        paint.stages.push([now(), label])
        if (!milestones.has(label)) {
          milestones.add(label)
          paint.lastAdvance = now()
        }
        if (paint.stages.length % 10 === 0) console.debug('progress', ...paint.stages.at(-1))
      } else paint.screens.push([now(), d.error || d.targets.length, d.length])
    })
  })
  if (type === webkit) page.setDefaultTimeout(150000)
  await instrument(page)
  let previous
  const capture = async (label) => {
    const file = name + '-' + label + '.png'
    const png = PNG.sync.read(await page.screenshot({ path: dir + '/' + file }))
    const ink = (x, y, w, h) => {
      let count = 0
      for (let j = y * dpr; j < (y + h) * dpr; j++)
        for (let i = x * dpr; i < (x + w) * dpr; i++) if (png.data[(j * png.width + i) * 4] < 160) count++
      return count
    }
    const regions = mobile
      ? {
          value: label === 'pinched' ? ink(40, 160, 230, 65) : ink(26, 107, 153, 43)
        }
      : {
          toggle: ink(58, 0, 66, 50),
          title: ink(124, 0, 300, 50),
          card: ink(96, 118, 260, 155),
          plot: ink(100, 393, 1260, 170)
        }
    if (label.startsWith('acme')) {
      Object.assign(regions, {
        heading: ink(80, 74, 300, 32),
        label: ink(98, 137, 130, 29),
        value: ink(98, 168, 160, 37),
        links: ink(90, 319, 220, 100)
      })
      if (previous) {
        let changed = 0
        for (let y = 168 * dpr; y < 205 * dpr; y++)
          for (let x = 98 * dpr; x < 258 * dpr; x++) {
            const i = (png.width * y + x) * 4
            if (Math.abs(previous[i] - png.data[i]) > 50) changed++
          }
        regions.changed = changed
      }
      previous = png.data
    }
    report.captures.push({ file, ...regions })
    console.log(file, regions)
  }
  try {
    await page.goto(url, { waitUntil: 'domcontentloaded' })
    await capture('open')
    // The four simultaneous desktop runs can still be advancing through
    // layout at 100s. Keep that stall limit and a separate wall clock
    // bound. Repeated notifications of the same stage earn no extra time.
    const start = await page.evaluate(() => performance.now())
    const ready = await page.waitForFunction(({ start, stall }) => {
      if (seen.length || document.querySelector('main.retry')) return 'ready'
      if (performance.now() - Math.max(start, paint.lastAdvance || 0) >= stall) return 'stalled'
      return false
    }, { start, stall: type === webkit ? 1050000 : 100000 }, {
      timeout: type === webkit ? 1050000 : 300000
    })
    assert.equal(await ready.jsonValue(), 'ready', 'Startup stopped advancing')
    if (await page.evaluate(() => seen[0]?.error || !seen.length)) throw Error('Startup failed')
    const tap = async (key) => {
      const [x, y, index] = await page.evaluate((key) => {
        const t = seen.at(-1).targets.find((t) => t.key === key)
        return [t.x + t.w / 2, t.y + t.h / 2, seen.length]
      }, key)
      if (mobile) await page.touchscreen.tap(x, y)
      else await page.mouse.click(x, y)
      await page.waitForFunction((i) => seen.length > i, index)
    }
    if (!mobile && type === chromium) {
      // Check the actual GPU glyphs after the text edit as well as the
      // original top-of-page and collapsed paint cases below.
      report.scroll = []
      for (const y of [0, 304, 460]) {
        await page.evaluate(y => scrollTo(0, y), y)
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
        const file = name + '-rail-' + y + '.png'
        const png = PNG.sync.read(await page.screenshot({ path: dir + '/' + file }))
        const counts = [[0, 56], [181, 38], [766, 72]].map(([top, h]) => {
          let ink = 0
          for (let j = top * dpr; j < (top + h) * dpr; j++)
            for (let i = 0; i < 248 * dpr; i++) if (png.data[(j * png.width + i) * 4] < 160) ink++
          return ink
        })
        report.scroll.push({ file, y: await page.evaluate(() => scrollY), counts })
        assert.equal(report.scroll.at(-1).y, y)
        assert.ok(counts.every(n => n > 100 * dpr * dpr), file + ' missing sidebar text')
        assert.deepEqual(counts, report.scroll[0].counts)
      }
      await page.evaluate(() => scrollTo(0, 0))
      await page.waitForFunction(() => displayed.targets[0].y === 0)
    }
    if (!mobile) await tap('s')
    await capture('ready')
    await tap('A')
    await capture('clicked')
    if (!mobile) {
      await tap('A')
      await tap('8')
      await capture('acme')
      await tap('A')
      await capture('acme-clicked')
    } else if (type === chromium) {
      const session = await page.context().newCDPSession(page)
      await page.context().setOffline(true)
      await session.send('Emulation.setPageScaleFactor', { pageScaleFactor: 1.5 })
      await page.touchscreen.tap(86, 179)
      await page.waitForFunction(() => seen.at(-1).runs.some((r) => r.text === '$1,250.00'))
      await capture('pinched')
    }
  } catch (e) {
    report.failure = e.message
    console.log(name, e.message)
    await capture('failed').catch(() => {})
  } finally {
    Object.assign(
      report,
      await page.evaluate(() => ({
        ...window.paint,
        calls: window.calls,
        text: document.querySelector('main')?.textContent.slice(0, 64),
        targets: window.seen?.at(-1)?.targets?.slice(0, 3),
        framesChecked: window.framesChecked
      }))
    )
    writeFileSync(dir + '/' + name + '.json', JSON.stringify(report, null, 2))
    console.log(name, report.failure, report.log.slice(-4), report.cell, report.screens)
    await browser.close()
  }
  assert.ok(!report.failure, report.failure)
  assert.deepEqual(report.calls, [])
  if (process.platform === 'darwin' && ['chrome', 'chromium'].includes(name))
    assert.match(report.raster, /^enabled/)
  if (mobile) {
    for (const shot of report.captures.slice(1))
      assert.ok(shot.value > 100 * dpr * dpr, shot.file + ' missing amount')
  } else {
    // Absolute regions of the reference viewport, independent of the
    // presentation's hit rectangles. A working click alone is insufficient.
    for (const shot of report.captures.slice(1)) {
      for (const key of ['toggle', 'title', 'card'])
        assert.ok(shot[key] > 28 * dpr * dpr, shot.file + ' missing ' + key)
      if (shot.file.includes('acme')) {
        for (const key of ['heading', 'label', 'value', 'links'])
          assert.ok(shot[key] > 40 * dpr * dpr, shot.file + ' missing ' + key)
      } else assert.ok(shot.plot > 3000 * dpr * dpr, shot.file + ' missing chart')
    }
    assert.ok(report.captures.at(-1).changed > 100 * dpr * dpr, name + ' card value unchanged')
  }
}
const engines = { chromium, webkit, firefox, software: chromium, chrome: chromium }
const jobs = (process.env.ENGINE || 'chromium,webkit,firefox').split(',')
const results = await Promise.allSettled(jobs.map((name) => exercise(name, engines[name])))
for (const result of results)
  if (result.status === 'rejected') {
    console.error(result.reason)
    process.exitCode = 1
  }
