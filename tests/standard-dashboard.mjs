import { instrument, audit, legacyToggle, fonts, controls } from './standard-dashboard-audit.mjs'
import { decode } from '../standard/decode.mjs'
import { recovery } from './standard-dashboard-recovery.mjs'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { observePageFont } from './standard-font-response.mjs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'

const dir = 'test-results/standard-dashboard/'
const assets = [
  'index.html',
  'loading.lua',
  'schedule.txt',
  'bindings.mjs',
  'app.txt',
  'Standard.ttf',
  'app.mjs',
  'text.mjs',
  'decode.mjs',
  'port.mjs',
  'modules.mjs',
  'flow.mjs',
  'series.mjs'
]
const disk = (f) => readFileSync('dist/standard-dashboard/' + f)
const hash = (data) => createHash('sha256').update(data).digest('hex')
const streams = JSON.parse(readFileSync(dir + 'streams.json'))
for (const file of assets.filter(f => /\.(mjs|html)$/.test(f)))
  assert.doesNotMatch(disk(file).toString(), /canvas|webassembly|bitmap|webgl|webgpu|<svg|new Worker/i)
const server = createServer((req, res) => {
  const name = req.url.split('?')[0].slice(1) || 'index.html'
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
  await instrument(page)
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
      assert.ok(f.error && !f.length)
      return
    }
    assert.ok(!f.error, f.error)
    assert.equal(after.width, f.width)
    assert.equal(f.width, page.viewportSize().width)
    assert.equal(f.length, await page.evaluate(() => document.querySelector("main").firstChild.length))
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
    // A native scroll can reposition a target since the last action.
    const point = await page.evaluate(async key => {
      const current = () => displayed.targets.find(t => t.key === key)
      await new Promise(resolve => requestAnimationFrame(resolve))
      const t = current()
      if (!t) return
      const center = t.y + t.h / 2
      if (center - scrollY < 1 || center - scrollY >= innerHeight) {
        scrollTo(0, center - innerHeight / 2)
        await new Promise(resolve => requestAnimationFrame(resolve))
      }
      return [t.x + t.w / 2, current().y + t.h / 2 - scrollY]
    }, k)
    assert.ok(point, 'missing ' + k + ' in ' + keyList(frame))
    const [x, y] = point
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
  // Follow the same versioned request as the boot script. Keep the CDP
  // observer scoped to that exact URL, including its content version.
  const fontPath = disk('index.html').toString().match(/\.\/Standard\.ttf\?v=[0-9a-f]{16}/)
  assert.ok(fontPath, 'Missing versioned font request in built document')
  const fontResponse = await observePageFont(page, new URL(fontPath[0], url).href, disk('Standard.ttf').length)
  await page.goto(url)
  await wait('initial')
  report.loading = await page.evaluate(() => window.loading)
  assert.ok(report.loading < frame.at)
  report.fonts = await fonts(page)
  assert.equal(report.fonts.length, 1)
  assert.ok(report.fonts[0].isCustomFont)
  assert.equal(report.fonts[0].familyName, 'Standard Lua UI')
  const traces = await page.evaluate(() => probes)
  assert.equal(traces.filter(t => !t.event).length, modules.size + 1)
  const budget = await page.evaluate(() => widths.get('\ue815'))
  assert.ok(Number.isInteger(budget) && budget > 0 && budget <= 16)
  const library = disk('schedule.txt').toString().split('\x1e').map(row=>row.split('\x1f')[1])
  for (const entry of traces) {
    if (entry.args) assert.equal(entry.fuel, 27 * 1024)
    else assert.equal(entry.fuel, entry === traces[0] ? 2048 : budget * 1024)
    const id = entry.source === disk('loading.lua').toString() ? 'loading' :
      [...modules].find(([, v]) => v === entry.source)?.[0]
    assert.ok(id || (entry.args && library.includes(entry.source)))
    assert.equal(entry.start, 129)
    assert.equal(entry.end, 130)
    if (entry.args) {
      // Deferred calls have runtime arguments. native.json verifies each
      // complete record against ot, independently of the initial strip.
      assert.ok(entry.args.length && entry.marks.at(-1) === 0)
    } else assert.deepEqual(entry.marks, streams[id + ':' + entry.event], id)
  }
  if (!mobile) {
    writeFileSync(dir + 'initial.json', JSON.stringify(traces, null, 2))
    writeFileSync(dir + 'display.txt', await page.evaluate(() => document.querySelector('main').textContent))
  }
  for (const response of responses) {
    const file = response.url().slice(url.length).split('?')[0] || 'index.html'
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
  // Same page, same Text and font. Rendering this exact selector stream
  // through the complete default feature must give identical pixels.
  const placed = await page.evaluate(() => {
    const main = document.querySelector('main')
    const active = getComputedStyle(main).fontFeatureSettings
    main.classList.remove('placed')
    return active
  })
  assert.match(placed, /"DPLY"/)
  const full = PNG.sync.read(await page.screenshot({fullPage:true, path:dir+width+'-default.png'}))
  assert.ok(png.data.equals(full.data))
  report.placement = {features:placed, identical:true}
  await page.evaluate(() => document.querySelector('main').classList.add('placed'))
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
  const before = count
  if (a.y === b.y) await page.mouse.click((a.x + a.w + b.x) / 2, a.y + 20)
  else await page.touchscreen.tap(a.x + 10, (a.y + a.h + b.y) / 2)
  await tap('A')
  assert.equal(count, before + 1)
  has(frame, '-3.8%$1,111.11Revenue dipped slightlyNovember vs. October')
  has(frame, '-20%1,234')
  const probes = await page.evaluate(n => self.probes.slice(n), traces.length)
  assert.deepEqual(
    probes.map((p) => p.event),
    ['A', 'Y']
  )
  for (const p of probes) {
    const name = [...modules].find(([, v]) => v === p.source)?.[0]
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
  await page.evaluate(() => scrollTo(0, document.documentElement.scrollHeight))
  const bottom = await page.evaluate(() => scrollY + innerHeight)
  assert.equal(bottom, frame.height)
  await page.screenshot({path:dir + width + '-footer.png'})
  await page.evaluate(() => scrollTo(0, 0))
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
  // The ninth single check exhausted a shared-language font when the
  // Lua component emitted a separate Row for every adjacent index.
  // Inspect the actual frame, including a reverse-ordered selection.
  const ranges = await page.evaluate(() => self.probes.filter(
    q => q.args?.[0] === 'cieadbghjk' && ['jhgbdaeic','kjhgbdaeic'].includes(q.args[1])
  ))
  for (const n of [9,10]) {
    const probe = ranges.find(q => q.args[1].length === n)
    assert.equal(probe?.source, modules.get('docs/sources'))
    assert.equal(probe.marks.at(-1), 0)
    const refs = decode(probe.marks, (node, id, value) => node[id] = value, true)
    assert.deepEqual(refs.children.map(r => [r[32],r[5]]), [['1',String(n)]])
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
        const mount = document.querySelector('main')
        for (const { x, y } of points)
          mount.dispatchEvent(new MouseEvent('click', { clientX: x + 8, clientY: y + 8 }))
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
    fragments.push(await legacyToggle(page))
    const altered = fragments
      .join('\x1e')
      .replace('Total Revenue', 'Net revenue')
      .replace('$1,250.00', '$8,004.15')
      .replace('Text("355")', 'Text("755")')
      .replace('span = "w"', 'span = "t"')
      .replace('Keep(status ~= "Done")', 'Keep(status ~= "In progress")')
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
    // The renderer must no longer fetch interpolation coefficients.
    // Probe the legacy paged port explicitly to retain the transport test.
    // These operations are now emitted as row references by Lua.
    // Keep the original browser-vs-ot assertions on their retired ports
    // and prove that the real application didn't invoke them.
    const retired = ['tail90','tail30','tail7','selection','first7','last7',
      'selectedDone','hideDone','hideProgress'].map(name => expected[name].input)
    const predicates = await page.evaluate(() => probes.filter(r => r.args && r.end===130))
    for (const args of ['start,7','end,7','start,30','end,30','start,90','end,90'])
      assert.ok(predicates.some(r => r.args.join()===args && r.source.includes('Range(index, index)')), args)
    for (const status of ['Done','In progress']) {
      const source = predicates.filter(r=>r.source.includes('Keep(status ~= "' + status + '")'))
      assert.ok(source.some(r=>r.args.join()===status+',except' &&
        !String.fromCharCode(...r.marks).includes('self')))
      assert.ok(source.some(r=>r.args[0]!==status && r.args[1]==='except' &&
        String.fromCharCode(...r.marks).includes('self')))
    }
    const ports = await page.evaluate(async retired => {
      const keys = [...queries.keys()]
      if (keys.some(key => key.startsWith('\ue800\uf302'))) throw Error('Legacy profile requested')
      const url = performance.getEntriesByType('resource').find(e => e.name.includes('/port.mjs?')).name
      const { measure, node, displayRun } = await import(url)
      const frame = node.data
      try {
        for (const input of retired) {
          if (keys.includes(input)) throw Error('Legacy selector requested')
          measure(input, 130)
        }
        for (let j = 0; j < 64; j++) {
          const s = '\ue800\uf302' + String.fromCharCode(0xf380 + j) + '\ue801' + '\ue813'.repeat(256)
          if (measure(s, 66).length < 64) break
        }
      } finally {
        displayRun(frame)
      }
      return [...new Set(keys.map(k => k.codePointAt(0) - 0xf9100).filter(i => i > 0))]
    }, retired)
    for (let i = 1; i <= 27; i++) assert.ok(ports.includes(i), 'missing layout port ' + i)
    const data = await page.evaluate(() => ({
      queries: Object.fromEntries(queries),
      widths: Object.fromEntries(widths)
    }))
    report.operations = {}
    for (const [name, op] of Object.entries(expected)) {
      if (!op.browser) continue
      let observed = data.queries[op.input]?.marks
      if (op.pad) {
        observed = []
        for (let j = 0; j < 64; j++) {
          const page = data.queries['\ue800' + op.input[1] + String.fromCharCode(0xf380 + j) + '\ue801'].marks
          observed.push(...page)
          if (page.length < 64) break
        }
      }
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
  }
  // Exercise the same UTF-8 programs on the one Text node. The
  // original only increments, while the two predicates reset at
  // different local thresholds. Check every transition against ot.
  if (mobile) await resize(390, 844)
  const counter = readFileSync('standard/app.lua', 'utf8')
  const changed = counter.replace('n == step', 'n == step * 2')
  assert.notEqual(changed, counter)
  await page.evaluate(() => {
    window.counterInputs = []
    addEventListener('pointerdown', e => counterInputs.push([e.pointerType, e.isTrusted]))
  })
  for (const [name, source, steps] of [
    ['original', readFileSync('tests/standard-1337.lua', 'utf8'), [[1,0], [1,5], [2,5]]],
    ['counter', counter, [[1,0], [1,5], [0,5], [0,0]]],
    ['changed', changed, [[1,0], [1,5], [2,5], [2,10]]]
  ]) {
    await paste(source, name)
    assert.deepEqual(frame.targets.map(t => t.label), ['Stars 0', 'Votes 0'])
    for (const [i, [a, b]] of steps.entries()) {
      const events = 'ABAB'.slice(0, i + 1)
      await tap(events.at(-1), name + '-' + events)
      const probe = await page.evaluate(() => self.probes.at(-1))
      assert.equal(probe.source, source)
      assert.equal(probe.event, events)
      assert.deepEqual(probe.marks, streams[name + ':' + events])
      assert.deepEqual(frame.targets.map(t => t.label), ['Stars ' + a, 'Votes ' + b])
      assert.deepEqual(frame.runs.map(r => r.text), ['Stars', String(a), 'Votes', String(b)])
      if (i >= 2) await capture(name + '-' + events)
    }
  }
  report.counterInputs = await page.evaluate(() => counterInputs)
  assert.deepEqual(report.counterInputs, Array(11).fill([mobile ? 'touch' : 'mouse', true]))
  if (!mobile) {
    const actual = await page.evaluate(() => ({
      probes, queries: [...queries.values()], advances: Object.fromEntries(widths)
    }))
    writeFileSync(dir + 'native.json', JSON.stringify(actual))
    await key('e')
    report.controls = await controls(page, dir)
    has(frame, 'Total Revenue')
    has(frame, '0 of 10 selected')
  }
  report.audit = await audit(page)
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
