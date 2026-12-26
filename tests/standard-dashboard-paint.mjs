import assert from 'node:assert/strict'
import { chromium, firefox, webkit } from 'playwright'
import { createServer } from 'node:http'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { instrument } from './standard-dashboard-audit.mjs'

const server = createServer((req, res) => {
  const name = new URL(req.url, 'http://localhost').pathname.slice(1) || 'index.html'
  if (!/^[\w.-]+\.(html|txt|mjs|lua|ttf)$/.test(name)) return res.writeHead(404).end()
  res.setHeader(
    'content-type',
    name.endsWith('html')
      ? 'text/html'
      : name.endsWith('.mjs')
        ? 'text/javascript'
        : name.endsWith('.ttf')
          ? 'font/ttf'
          : 'text/plain'
  )
  try {
    res.end(readFileSync('dist/standard-dashboard/' + name))
  } catch {
    res.writeHead(404).end()
  }
})
if (!process.argv[2]) await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
const url = process.argv[2] || 'http://127.0.0.1:' + server.address().port + '/'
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
        paint.stages.push([now(), document.querySelector('main').textContent.slice(0, 300)])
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
    await page.waitForFunction(() => seen.length || !!document.querySelector('main.retry'), null, {
      timeout: type === webkit ? 1050000 : 100000
    })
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
server.close()
for (const result of results)
  if (result.status === 'rejected') {
    console.error(result.reason)
    process.exitCode = 1
  }
