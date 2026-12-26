import { recovery } from './standard-dashboard-recovery.mjs'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { observeFont } from './standard-font-response.mjs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'

const dir = 'test-results/standard-dashboard/'
const assets = [
  'index.html',
  'loading.lua',
  'app.txt',
  'Standard.ttf',
  'app.mjs',
  'worker.mjs',
  'layout.mjs',
  'port.mjs',
  'modules.mjs',
  'flow.mjs',
  'series.mjs'
]
const disk = (f) => readFileSync('dist/standard-dashboard/' + f)
const hash = (data) => createHash('sha256').update(data).digest('hex')
const streams = JSON.parse(readFileSync(dir + 'streams.json'))
const server = createServer((req, res) => {
  const name = req.url.slice(1) || 'index.html'
  if (!assets.includes(name)) return res.writeHead(404).end()
  res.setHeader(
    'content-type',
    name.endsWith('.mjs')
      ? 'text/javascript'
      : name.endsWith('html')
        ? 'text/html'
        : name.endsWith('.ttf')
          ? 'font/ttf'
          : 'text/plain'
  )
  res.end(disk(name))
})
if (!process.argv[2]) await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
const url = process.argv[2] || 'http://127.0.0.1:' + server.address().port + '/'
const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const summary = { version: browser.version(), url, checks: [] }
const save = () => writeFileSync(dir + 'browser.json', JSON.stringify(summary, null, 2))
const bundle = disk('app.txt').toString()
const modules = new Map(bundle.split('\x1e').map((row) => row.split('\x1f')))
const names = [
  'Dashboard',
  'Lifecycle',
  'Analytics',
  'Projects',
  'Team',
  'Data Library',
  'Reports',
  'More',
  'Acme Inc.',
  'shadcn'
]
const text = (f) => f.runs.map((r) => r.text).join('')
const has = (f, s) => assert.ok(text(f).includes(s), s + ' missing from ' + text(f))
const find = (f, k) => f.targets.find((t) => t.key === k)
const keyList = (f) => f.targets.map((t) => t.key).join('')
const separate = (a, b) => a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y
const pixel = (png, x, y) =>
  png.data.subarray(4 * (y * png.width + x), 4 * (y * png.width + x) + 3).toString('hex')

async function exercise(width, dpr) {
  const mobile = width < 600
  const viewport = { width, height: mobile ? 844 : 820 }
  const context = await browser.newContext({
    viewport,
    hasTouch: true,
    isMobile: mobile,
    deviceScaleFactor: dpr
  })
  const page = await context.newPage()
  const responses = [],
    errors = [],
    requests = []
  const report = { viewport, dpr, requests, errors, assets: {}, frames: [] }
  summary.checks.push(report)
  context.on('request', (r) => requests.push(r.url()))
  context.on('response', (r) => responses.push(r))
  context.on('requestfailed', (r) => errors.push(r.url()))
  page.on('pageerror', (e) => errors.push(e.message))
  await page.addInitScript(() => {
    window.seen = []
    window.Worker = class extends Worker {
      constructor(...args) {
        super(...args)
        this.addEventListener('message', ({ data: { bitmap, ...d } }) => {
          if (d.pending) {
            window.loading = performance.now()
            return
          }
          seen.push({ ...d, pixels: bitmap && [bitmap.width, bitmap.height], at: performance.now() })
        })
      }
    }
  })
  let frame,
    count = 0
  async function wait(name, expected = 1, fail = false, start = 0) {
    await page.waitForFunction((n) => seen.length >= n, count + expected, { timeout: 120000 })
    const after = await page.evaluate(
      () =>
        new Promise((resolve) =>
          requestAnimationFrame(() =>
            requestAnimationFrame(() =>
              resolve({
                count: seen.length,
                frame: seen.at(-1),
                now: performance.now(),
                scroll: scrollY,
                width: document.documentElement.scrollWidth
              })
            )
          )
        )
    )
    count = after.count
    const f = after.frame
    report.frames.push({ name, ms: Math.round(after.now - start), scroll: after.scroll, ...f })
    if (fail) {
      assert.ok(f.error && !f.pixels)
      return
    }
    assert.ok(!f.error, f.error)
    assert.equal(after.width, f.width)
    assert.equal(f.width, page.viewportSize().width)
    assert.deepEqual(f.pixels, [f.width * dpr, f.height * dpr])
    assert.equal(new Set(keyList(f)).size, f.targets.length)
    for (const array of [f.targets, f.runs]) {
      for (const [i, a] of array.entries()) {
        assert.ok(a.x >= 0 && a.y >= 0 && a.x + a.w <= f.width && a.y + a.h <= f.height, JSON.stringify(a))
        for (const b of array.slice(i + 1)) assert.ok(separate(a, b), JSON.stringify([a, b]))
      }
    }
    if (find(f, '0')) {
      const current = f.route[0]
      assert.deepEqual(
        f.targets.filter((t) => t.label.endsWith(', current')).map((t) => t.key),
        [current]
      )
      assert.equal(find(f, current).label, names[current] + ', current')
    }
    frame = f
    console.log(width, name, Math.round(after.now - start), keyList(f))
  }
  async function capture(name) {
    const file = width + '-' + name + '.png'
    const bytes = await page.screenshot({ fullPage: true, path: dir + file })
    const png = PNG.sync.read(bytes)
    assert.equal(png.width, frame.width * dpr)
    report.frames.at(-1).shot = file
    return png
  }
  const clock = () => page.evaluate(() => performance.now())
  async function tap(k, name = k) {
    const t = find(frame, k)
    assert.ok(t, 'missing ' + k + ' in ' + keyList(frame))
    const y = await page.evaluate(
      (y) => {
        if (y - scrollY < 1 || y - scrollY >= innerHeight) scrollTo(0, y - innerHeight / 2)
        return y - scrollY
      },
      t.y + t.h / 2
    )
    const x = t.x + t.w / 2
    const start = await clock()
    if (mobile) await page.touchscreen.tap(x, y)
    else await page.mouse.click(x, y)
    await wait(name, 1, false, start)
    report.frames.at(-1).point = [x, y]
  }
  async function key(k) {
    const start = await clock()
    await page.keyboard.press(k)
    await wait('key ' + k, 1, false, start)
  }
  async function resize(width, height) {
    const start = await clock()
    await page.setViewportSize({ width, height })
    await wait('resize ' + width, 1, false, start)
  }
  async function paste(value, name, fail = false) {
    const start = await clock()
    await page.evaluate((s) => {
      const clipboardData = new DataTransfer()
      clipboardData.setData('text/plain', s)
      dispatchEvent(new ClipboardEvent('paste', { clipboardData }))
    }, value)
    await wait(name, 1, fail, start)
  }
  const ready = page.waitForEvent('worker')
  const fontResponse = await observeFont(page, url + 'Standard.ttf', disk('Standard.ttf').length)
  await page.goto(url)
  const worker = await ready
  await wait('initial')
  report.loading = await page.evaluate(() => window.loading)
  assert.ok(report.loading < frame.at)
  report.wasm = [
    await page.evaluate(() => typeof WebAssembly),
    await worker.evaluate(() => typeof WebAssembly)
  ]
  assert.deepEqual(report.wasm, ['undefined', 'undefined'])
  assert.equal(await worker.evaluate(() => typeof document), 'undefined')
  assert.equal(await page.locator('canvas').count(), 1)
  assert.equal(await page.locator('body *:not(canvas,script)').count(), 0)
  for (const response of responses) {
    const file = response.url().slice(url.length) || 'index.html'
    assert.ok(assets.includes(file), file)
    const body = file === 'Standard.ttf' ? await fontResponse() : await response.body()
    assert.equal(hash(body), hash(disk(file)), file)
    assert.equal(response.status(), 200)
    report.assets[file] = { bytes: body.length, sha256: hash(body), status: response.status() }
  }
  assert.deepEqual(Object.keys(report.assets).sort(), [...assets].sort())
  const loaded = requests.length
  await context.setOffline(true)
  const png = await capture('initial')
  const a = find(frame, 'A'),
    b = find(frame, 'B')
  assert.equal(pixel(png, a.x * dpr, a.y * dpr), 'ffffff')
  assert.equal(pixel(png, (a.x + 28) * dpr, a.y * dpr), 'e3e3e5')
  assert.equal(pixel(png, (a.x + 28) * dpr, (a.y + 4) * dpr), 'ffffff')
  for (const s of [
    'Dashboard',
    'Total Revenue',
    'New Customers',
    'Active Accounts',
    'Growth Rate',
    '$1,250.00',
    '1,234',
    '45,678',
    '4.5%',
    'December vs. November',
    'Oct 3 - Dec 31',
    '25,210',
    '20,514',
    '0 of 10 selected',
    'Supporting documentation'
  ])
    has(frame, s)
  // Observe the actual native glyph measurements without replacing any data.
  await worker.evaluate(() => {
    const p = OffscreenCanvasRenderingContext2D.prototype
    const fill = p.fillText,
      read = p.getImageData
    self.probes = []
    self.queries = new Map()
    self.widths = new Map()
    let active
    const measure = p.measureText
    p.measureText = function (s, ...args) {
      const result = measure.call(this, s, ...args)
      if (s.length && s.charCodeAt(0) >= 0xea00 && s.charCodeAt(0) < 0xee00) widths.set(s, result.width)
      return result
    }
    p.fillText = function (s, ...args) {
      active = undefined
      if (s.startsWith('\ue800')) {
        const input = s.split('\ue810')[0]
        if (!queries.has(input)) {
          active = {}
          queries.set(input, active)
        }
      }
      if (s.includes('\u0100'))
        probes.push({
          input: s.split('\u0100')[0].replaceAll('\u01a0', '\n'),
          event: s.split('\u0100')[1].split('\u01b1')[0]
        })
      return fill.call(this, s, ...args)
    }
    p.getImageData = function (...args) {
      const image = read.call(this, ...args)
      const probe = active || probes.at(-1)
      if (probe && !probe.marks) {
        probe.marks = []
        for (let x = 2; x < image.width; x += 2) {
          let y = 0
          while (y < image.height && image.data[(y * image.width + x) * 4 + 3] < 128) y++
          if (image.height - y === 129) break
          probe.marks.push(image.height - y - 1)
        }
      }
      return image
    }
  })
  const before = count
  if (a.y === b.y) await page.mouse.click((a.x + a.w + b.x) / 2, a.y + 20)
  else await page.touchscreen.tap(a.x + 10, (a.y + a.h + b.y) / 2)
  await tap('A')
  assert.equal(count, before + 1)
  has(frame, '-3.8%$1,111.11Revenue dipped slightlyNovember vs. October')
  has(frame, '-20%1,234')
  const probes = await worker.evaluate(() => self.probes)
  assert.deepEqual(
    probes.map((p) => p.event),
    ['A', 'Y']
  )
  for (const p of probes) {
    const name = [...modules].find(([, v]) => v === p.input)?.[0]
    assert.ok(name)
    assert.deepEqual(p.marks, streams[name + ':' + p.event])
  }
  report.probes = probes
  await capture('A')
  await tap('B')
  has(frame, '+8.1%1,543')
  await tap('A', 'ABA')
  has(frame, '+12.5%$1,250.00')
  has(frame, '+8.1%1,543')
  await capture('ABA')
  await tap('C')
  has(frame, '+5.2%40,603')
  await tap('D')
  has(frame, '-2.3%4.3%')
  await tap('p')
  assert.equal(text(frame).split('November vs. October').length, 5)
  await tap('p')
  assert.equal(text(frame).split('December vs. November').length, 5)
  await tap('t')
  for (const s of ['Dec 2 - Dec 31', '8,192', '6,737']) has(frame, s)
  await tap('n')
  has(frame, 'Oct 3 - Dec 31')
  await tap('w')
  for (const s of ['Dec 25 - Dec 31', '2,025', '1,629']) has(frame, s)
  await tap('c')
  await tap('i')
  function preserved() {
    has(frame, 'Dec 25 - Dec 31')
    has(frame, '2 of 10 selected')
    assert.equal(find(frame, 'c').label, 'Cover page, checked')
    assert.equal(find(frame, 'i').label, 'Table of contents, checked')
  }
  preserved()
  await capture('two')
  if (mobile) {
    await resize(320, 844)
    preserved()
    await capture('narrow')
    await tap('m')
    preserved()
    await capture('rail')
  }
  await tap('2')
  assert.ok(!find(frame, 'A') && !find(frame, 'c'))
  has(frame, 'Daily average522Busiest day / Dec 25751Mobile share44%')
  await capture('analytics')
  await tap('2')
  assert.equal(frame.route, '20')
  await tap('4')
  has(frame, 'Documents by reviewer')
  has(frame, 'Eddie Lake')
  await tap('I')
  has(frame, 'Executive summary')
  await capture('team')
  await tap('r')
  assert.equal(frame.route, '20')
  await tap('r', 'restored')
  assert.equal(frame.route, '0')
  preserved()
  await capture('back')
  if (mobile) {
    await resize(844, 390)
    preserved()
    await capture('landscape')
    await resize(320, 844)
    await tap('m')
    preserved()
  } else {
    await resize(1280, 820)
    preserved()
    await capture('1280')
  }
  await tap('u')
  has(frame, '10 of 10 selected')
  await capture('all')
  await tap('u')
  has(frame, '0 of 10 selected')
  for (const [i, k] of [...'cieadbghjk'].entries()) {
    await tap(k)
    has(frame, i + 1 + ' of 10 selected')
    assert.ok(find(frame, k).label.endsWith(', checked'))
  }
  await tap('u')
  has(frame, '0 of 10 selected')
  if (!mobile) {
    await tap('1')
    await tap('F')
    has(frame, 'Documents by status')
    has(frame, 'Executive summary')
    await tap('3')
    has(frame, '4 of 10 complete')
    await tap('x')
    await capture('original-filter')
    has(frame, 'Show all')
    assert.ok(!text(frame).includes('Table of contents'))
    await tap('5')
    for (const k of 'cie6') await tap(k)
    has(frame, '2 / 3Total target38Total limit51')
    await tap('o')
    await tap('e')
    await tap('r')
    has(frame, '1 / 2Total target20Total limit27')
    await capture('reports')
    for (const [to, expected] of [
      ['7q', 'Daily average'],
      ['7y', 'Selected documents'],
      ['7f', 'Documents by reviewer'],
      ['7l', 'Proposal /'],
      ['7o', 'Documents'],
      ['8', 'Monthly performance'],
      ['9', 'My selection (2)']
    ]) {
      for (const k of to) await tap(k)
      has(frame, expected)
    }
    await tap('0')
    await tap('s')
    assert.equal(find(frame, '2').w, 44)
    await key('r')
    // Hold the real inputs until all positions have been resolved in the
    // old frame. A remains retired after returning to the first route.
    const start = await clock()
    await page.evaluate(
      (points) => {
        const canvas = document.querySelector('canvas')
        for (const { x, y } of points)
          canvas.dispatchEvent(new MouseEvent('click', { clientX: x + 8, clientY: y + 8 }))
      },
      [...'230A'].map((k) => find(frame, k))
    )
    await wait('burst', 3, false, start)
    await tap('r')
    assert.equal(frame.route, '320')
    await tap('0')
    has(frame, '$1,250.00')
    await key('r')
    for (const k of '8012') {
      await key('Tab')
      assert.equal(frame.focus, k)
    }
    await key('Space')
    assert.equal(frame.route, '20')
    await key('Shift+Tab')
    assert.equal(frame.focus, 'w')
    await key('Enter')
    has(frame, 'Dec 25 - Dec 31')
    await tap('t')
    has(frame, 'Busiest day / Dec 17821')
    await capture('original-peak')
    // Same loaded face, changed Lua data, order and callback. No reload.
    const fragments = bundle.split('\x1e')
    const left = fragments.findIndex((m) => m.startsWith('cards/a+'))
    const right = fragments.findIndex((m) => m.startsWith('cards/b+'))
    const first = fragments[left]
    fragments[left] = fragments[right]
    fragments[right] = first
    const altered = fragments
      .join('\x1e')
      .replace('Total Revenue', 'Net revenue')
      .replace('$1,250.00', '$8,004.15')
      .replace('Text("355")', 'Text("755")')
      .replace('span = "w"', 'span = "t"')
      .replace('selectBy="except", tag="Done"', 'selectBy="except", tag="In progress"')
      .replace('Hide completed', 'Hide active')
      .replaceAll('curve=1, guides=5', 'curve=2, guides=3')
    await paste(altered, 'data and callback')
    has(frame, 'Net revenue+12.5%$8,004.15')
    assert.ok(find(frame, 'A').x > find(frame, 'B').x)
    has(frame, '25,610')
    await tap('w', 'redirected choice')
    has(frame, 'Dec 2 - Dec 31')
    has(frame, '8,592')
    await capture('altered')
    await tap('2')
    has(frame, 'Busiest day / Dec 311,016')
    await capture('changed-peak')
    await tap('3')
    await tap('x')
    has(frame, 'Table of contents')
    assert.ok(!text(frame).includes('Cover page'))
    await capture('changed-filter')
    await tap('0')
    // Compare the exact arguments and native glyph projections against
    // independent HarfBuzz runs, not merely their final presentation.
    const expected = JSON.parse(readFileSync(dir + 'operations.json'))
    const advances = JSON.parse(readFileSync(dir + 'advances.json'))
    const data = await worker.evaluate(() => ({
      queries: Object.fromEntries(queries),
      widths: Object.fromEntries(widths)
    }))
    report.operations = {}
    for (const [name, op] of Object.entries(expected)) {
      if (!op.browser) continue
      const observed = data.queries[op.input]?.marks
      assert.deepEqual(observed, op.ot.output, name)
      report.operations[name] = { input: op.input, output: observed }
    }
    for (const [run, info] of Object.entries(advances))
      assert.equal(data.widths[run], info.width, 'native width ' + info.width)
    report.widths = data.widths
    await paste('return function() return Row {', 'malformed', true)
    await tap('A', 'last valid state')
    has(frame, '$1,111.11')
    has(frame, '8,592')
    await paste(readFileSync('standard/app.lua', 'utf8'), 'counter')
    for (const k of 'ABA') await tap(k)
    const counter = await worker.evaluate(() => self.probes.at(-1))
    assert.deepEqual(counter.marks, streams['counter:ABA'])
    await capture('counter')
    report.deleted = await worker.evaluate(
      async ([control, src]) => {
        const bytes = Uint8Array.from(atob(control), (c) => c.charCodeAt(0))
        self.fonts.add(await new FontFace('Control', bytes).load())
        const ctx = new OffscreenCanvas(2, 2).getContext('2d')
        ctx.font = '64px Control'
        ctx.textRendering = 'geometricPrecision'
        return ctx.measureText(src.replaceAll('\n', '\u01a0') + '\u0100Y\u01b1' + '\u01b0'.repeat(16384))
          .width
      },
      [readFileSync(dir + 'control.ttf', 'base64'), probes.at(-1).input]
    )
    assert.equal(report.deleted, 0)
  }
  report.offlineRequests = requests.length - loaded
  assert.equal(report.offlineRequests, 0)
  assert.deepEqual(errors, [])
  save()
  await context.close()
}
try {
  await exercise(1440, 1)
  await exercise(390, 3)
  await recovery(browser, url, dir)
} finally {
  save()
  await browser.close()
  server.close()
}
