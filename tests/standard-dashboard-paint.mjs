import { chromium, firefox, webkit } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { instrument } from './standard-dashboard-audit.mjs'

const url = process.argv[2] || 'http://127.0.0.1:8192/'
const dir = process.env.SHOTS || 'test-results/paint'
mkdirSync(dir, { recursive: true })
const mobile = !!process.env.MOBILE
const viewport = mobile ? { width: 393, height: 852 } : { width: 1448, height: 832 }
const dpr = mobile ? 3 : 2
async function exercise(name, type) {
  const options = type === chromium ? { args: ['--js-flags=--jitless'], channel: 'chromium' } : {}
  if (process.env.CHROME && type === chromium) {
    delete options.channel
    options.executablePath = process.env.CHROME
  }
  const browser = await type.launch(options)
  const report = { engine: name, version: browser.version(), viewport, dpr, log: [], captures: [] }
  console.log(name, browser.version())
  const page = await browser.newPage({ viewport, deviceScaleFactor: dpr,
    hasTouch: mobile, isMobile: mobile && type !== firefox })
  page.on('console', m => report.log.push(m.text().slice(0, 300)))
  page.on('pageerror', e => report.log.push(e.message))
  await page.addInitScript(() => {
    Object.defineProperty(globalThis, 'WebAssembly', {value: undefined, configurable: true})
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
      return load.call(this).then(face => {
        paint.font = [now(), face.status]
        return face
      })
    }
    addEventListener('presentation', ({ detail: d }) => {
      if (d.pending) paint.stages.push([now(), document.querySelector('main').textContent.slice(0, 96)])
      else paint.screens.push([now(), d.error || d.targets.length, d.length])
    })
  })
  await instrument(page)
  const capture = async (label) => {
    const file = name + '-' + label + '.png'
    const png = PNG.sync.read(await page.screenshot({path: dir + '/' + file}))
    const ink = (x,y,w,h) => {
      let count = 0
      for (let j = y*dpr; j < (y+h)*dpr; j++)
        for (let i = x*dpr; i < (x+w)*dpr; i++)
          if (png.data[(j * png.width + i) * 4] < 160) count++
      return count
    }
    const regions = mobile ? {} : {
      toggle: ink(58,0,66,50), title: ink(124,0,300,50),
      card: ink(96,118,260,155), plot: ink(100,393,1260,170)
    }
    report.captures.push({file, ...regions})
    console.log(file, regions)
  }
  try {
    await page.goto(url, {waitUntil:'domcontentloaded'})
    await capture('open')
    await page.waitForFunction(() => seen.length, null, {timeout: 100000})
    if (await page.evaluate(() => seen[0].error)) throw Error('Startup failed')
    const tap = async key => {
      const [x,y,index] = await page.evaluate(key => {
        const t = seen.at(-1).targets.find(t => t.key === key)
        return [t.x+t.w/2,t.y+t.h/2,seen.length]
      }, key)
      if (mobile) await page.touchscreen.tap(x,y)
      else await page.mouse.click(x,y)
      await page.waitForFunction(i => seen.length > i, index)
    }
    if (!mobile) await tap('s')
    await capture('ready')
    await tap('A')
    await capture('clicked')
  } catch (e) {
    report.failure = e.message
    await capture('failed')
  } finally {
    Object.assign(report, await page.evaluate(() => ({...paint, calls, text: document.querySelector('main').textContent.slice(0,64),
      targets: seen.at(-1)?.targets?.slice(0,3), framesChecked})))
    writeFileSync(dir+'/'+name+'.json', JSON.stringify(report,null,2))
    console.log(name, report.failure, report.log.slice(-4), report.cell, report.screens)
    await browser.close()
  }
}
await Promise.all(Object.entries({chromium,webkit,firefox}).filter(([name]) =>
  !process.env.ENGINE || process.env.ENGINE === name).map(args => exercise(...args)))
