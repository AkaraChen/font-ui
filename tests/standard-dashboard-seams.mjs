import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'
import { instrument, audit } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const url = await dashboardSite(process.argv[2])
const viewport = { width: 813, height: 763 }
const out = process.env.SHOTS || 'test-results/paint/seams'
mkdirSync(out, { recursive: true })

// Pixel centres, in screenshot coordinates. Inspect the entire perimeter,
// including arc joins, excluding only the antialias fringe and foreground.
function pixels(png, scale, pinch = false) {
  const red = (x, y) => png.data[4 * (y * png.width + x)]
  function surface(x, y, w, h, r, color, outside, skip) {
    const stats = { inside: 0, exterior: 0, fillError: 0, spill: 0 }
    for (let j = Math.floor(y * scale) - 3; j < (y + h) * scale + 3; j++) {
      for (let i = Math.floor(x * scale) - 3; i < (x + w) * scale + 3; i++) {
        const u = (i + 0.5) / scale - x
        const v = (j + 0.5) / scale - y
        const dx = Math.max(0, r - u, u - w + r)
        const dy = Math.max(0, r - v, v - h + r)
        const distance = (Math.hypot(dx, dy) - r) * scale
        if (distance <= -1.6 && !skip(u, v)) {
          stats.inside++
          stats.fillError = Math.max(stats.fillError, Math.abs(red(i, j) - color))
        } else if (outside && distance >= 1.6 && distance <= 3) {
          stats.exterior++
          stats.spill = Math.max(stats.spill, Math.abs(red(i, j) - outside))
        }
      }
    }
    return stats
  }
  function range(x, y, w, h) {
    let min = 255, max = 0
    for (let j = Math.ceil(y * scale); j < (y + h) * scale - 1; j++)
      for (let i = Math.ceil(x * scale); i < (x + w) * scale - 1; i++) {
        min = Math.min(min, red(i, j))
        max = Math.max(max, red(i, j))
      }
    return [min, max]
  }
  const rail = surface(9, 99, 230, 38, 7, 240, 250, (u, v) => u >= 8 && u <= 114 && v >= 7 && v <= 31)
  if (pinch) return { rail } // Pinch crops off the right side.
  return {
    rail,
    button: surface(685, 11, 123, 34, 8, 20, 255, (u, v) => u >= 9 && u <= 108 && v >= 7 && v <= 24),
    card: surface(274, 82, 514, 175, 13, 255, null,
      (u, v) => (u > 16 && u < 207 && v > 16 && v < 158) || (u > 409 && u < 500 && v > 14 && v < 51)),
    badge: surface(690, 104, 76, 22, 11, 255, null, (u, v) => u > 7 && u < 70 && v > 2 && v < 20),
    border: range(460, 79, 200, 6),
    shadow: range(460, 258, 200, 5),
    amount: range(294, 130, 180, 38),
    label: range(718, 19, 70, 18)
  }
}

function inspect(report) {
  for (const [region, sample] of Object.entries(report)) {
    if (Array.isArray(sample)) continue
    assert.ok(sample.inside && sample.fillError <= 2 && sample.spill <= 2, region + ' ' + JSON.stringify(sample))
  }
  if (report.button) {
    assert.ok(report.border[0] <= 230 && report.border[1] === 255)
    assert.ok(report.shadow[0] >= 240 && report.shadow[0] <= 246 && report.shadow[1] === 255)
    assert.ok(report.amount[0] < 60 && report.label[1] > 200)
  }
}

async function exercise(channel) {
  const options = { channel, args: ['--js-flags=--jitless'] }
  if (process.env.CHROME && channel === 'chromium') {
    delete options.channel
    options.executablePath = process.env.CHROME
  }
  if (process.platform === 'linux' && process.env.SWIFTSHADER) {
    options.args.push('--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--enable-gpu',
      '--enable-gpu-rasterization', '--ignore-gpu-blocklist')
  }
  const browser = await chromium.launch(options)
  try {
    const session = await browser.newBrowserCDPSession()
    const { gpu } = await session.send('SystemInfo.getInfo')
    const renderer = gpu.auxAttributes.glRenderer
    const raster = gpu.featureStatus.rasterization
    console.log(channel, browser.version(), renderer, raster)
    assert.match(raster, /^enabled/)
    for (const dpr of [2.7625, 1.25, 1.5, 2.625, 3.125]) {
      // Changing only the CDP metrics in an existing context can leave the
      // old backing scale in place. Check the actual PNG width every time.
      const page = await browser.newPage({ viewport, deviceScaleFactor: dpr, isMobile: true, hasTouch: true })
      await instrument(page)
      await page.goto(url)
      await page.waitForFunction(() => seen.at(-1)?.targets?.length, null, { timeout: 120000 })
      await page.context().setOffline(true)
      const file = out + '/' + channel + '-' + dpr
      const shot = async (label) => PNG.sync.read(await page.screenshot({ path: file + label + '.png' }))
      const png = await shot('')
      const actual = await page.evaluate(() => devicePixelRatio)
      assert.ok(Math.abs(actual - dpr) < 0.0001)
      assert.ok(Math.abs(png.width - viewport.width * dpr) <= 1)
      const data = {
        version: browser.version(), renderer, raster, viewport, dpr, actual,
        width: png.width, height: png.height, initial: pixels(png, dpr)
      }
      if (dpr === 2.7625) {
        // A scroll updates scrollY synchronously. The compensating text
        // transform and clip are committed in the following scroll event.
        // Capture the stationary surface only after that commit has painted.
        data.scroll = []
        const scrollFrame = async top => {
          const state = await page.evaluate(async top => {
            const limit = document.documentElement.scrollHeight - innerHeight
            const target = top ?? limit
            scrollTo(0, target)
            const frame = () => new Promise(requestAnimationFrame)
            await frame()
            await frame()
            const { translate, clipPath } = document.querySelector('main').style
            return { target, y: scrollY, translate, clipPath }
          }, top)
          data.scroll.push(state)
          assert.equal(state.y, state.target)
          if (state.clipPath) {
            const offset = parseFloat(state.translate.split(' ')[1] ?? '0')
            assert.equal(state.y + offset, 0)
          }
        }
        await scrollFrame(null)
        await shot('-bottom')
        await scrollFrame(809)
        const chart = await shot('-chart')
        // A horizontal slice below both curves must be one shade.
        const row = Array.from({ length: 1200 }, (_, i) => chart.data[(960 * chart.width + 824 + i) * 4])
        // The last dark row and the first white row stay uniform at the
        // physical boundary even at the joins with the short tail pieces.
        const line = (y) => Array.from({ length: 252 }, (_, i) => png.data[(y * png.width + 1920 + i) * 4])
        data.edge = [Math.max(...line(123)), Math.min(...line(124))]
        data.wash = [Math.min(...row), Math.max(...row)]
        await scrollFrame(0)
        const cdp = await page.context().newCDPSession(page)
        const count = await page.evaluate(() => seen.length)
        await cdp.send('Emulation.setPageScaleFactor', { pageScaleFactor: 1.25 })
        await page.waitForFunction((n) => seen.length > n && visualViewport.scale === 1.25, count)
        const zoom = await shot('-zoom')
        data.zoom = { width: zoom.width, height: zoom.height, scale: await page.evaluate(() => visualViewport.scale) }
        data.pinch = pixels(zoom, dpr * data.zoom.scale, true)
      }
      data.audit = await audit(page)
      writeFileSync(file + '.json', JSON.stringify(data, null, 2))
      console.log(channel, dpr, data.initial, data.pinch, data.wash)
      inspect(data.initial)
      if (data.pinch) {
        inspect(data.pinch)
        assert.deepEqual(data.edge, [20, 255])
        assert.ok(data.wash[0] > 200 && data.wash[1] < 235 && data.wash[1] - data.wash[0] <= 3)
      }
      await page.close()
    }
  } finally {
    await browser.close()
  }
}

for (const channel of (process.env.ENGINE || 'chromium').split(',')) await exercise(channel)
