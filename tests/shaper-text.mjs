import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync, readdirSync } from 'node:fs'
import { launch, suite, compare, coordinator, action } from './shaper-driver.mjs'

const out = 'test-results/shaper/text/'
mkdirSync(out, { recursive: true })
const font = suite + 'experiment.ttf'
const bytes = readFileSync(font)
const sha256 = createHash('sha256').update(bytes).digest('hex')
// Read the actual character map independently of the browser and the worker.
const cmap = JSON.parse(execFileSync('python3', ['-c', `
import json, sys
from fontTools.ttLib import TTFont
f = TTFont(sys.argv[1])
print(json.dumps({cp: f.getGlyphID(g) for cp, g in f.getBestCmap().items()}))
`, font]))

const cases = []
const files = readdirSync('dist/browser')
assert.ok(!files.some(f => f.endsWith('.css')))
for (const name of ['worker.mjs', 'text.mjs', 'shaper.mjs', 'engine.mjs']) {
  const script = readFileSync('dist/browser/' + name, 'utf8')
  assert.doesNotMatch(script, /\b(window|document|HTMLElement|CSS|Path2D|SVGElement|drawImage|putImageData|fillRect)\b/)
}
assert.doesNotMatch(readFileSync('shaper/browser/display.cc', 'utf8'), /hb_font_draw|hb_draw_funcs/)


// This observes actual native text calls, including a separate focus run.
async function inspect(worker, call, width, name) {
  const { native } = compare(call)
  const state = await worker.evaluate(() => ({
    realm: self.constructor.name, window: typeof window, document: typeof document,
    text: self.draws, operations: self.ops, fonts: [...self.fonts].map(f => [f.family, f.status]),
    same: self.displayBytes === self.shaperBytes
  }))
  assert.equal(state.window, 'undefined')
  assert.equal(state.document, 'undefined')
  assert.equal(state.realm, 'DedicatedWorkerGlobalScope')
  assert.deepEqual(Object.keys(state.operations).sort(), ['clearRect', 'fillText', 'setTransform'])
  assert.deepEqual(state.fonts, [['ShapedUI', 'loaded']])
  assert.ok(state.same)
  const [marker, , , w] = call.glyphs[0]
  const counter = !call.input.includes('--@')
  const scale = width / (counter ? 11400 : w)
  const expected = call.glyphs.filter(([gid]) => counter || gid !== marker)
  assert.equal(state.text.length, expected.length)
  assert.ok(state.text.length)
  let pen = 0, maxError = 0
  for (const [i, [gid, , advance, dx, dy]] of expected.entries()) {
    const [cp, x, y, font] = state.text[i]
    assert.equal(cmap[cp], gid)
    assert.ok(cp >= 0xe000 && cp <= 0xf8ff)
    assert.ok(font.endsWith('px ShapedUI') && Math.abs(parseFloat(font) - call.upem * scale) < 0.001)
    maxError = Math.max(maxError, Math.abs(x - (pen + dx) * scale),
      Math.abs(y - ((counter ? 1750 : 0) - dy) * scale))
    pen += advance
  }
  assert.ok(maxError < 0.001)
  writeFileSync(out + name + '.json', JSON.stringify({ call, ...state }))
  writeFileSync(out + name + '.glyphs', native.stdout)
  const { text, ...meta } = state
  const item = { name, width, ...meta, maxError, calls: text.length, records: call.glyphs.length, ms: call.ms }
  cases.push(item)
  console.log(name, text.length, maxError)
  return item
}

async function verifyFont(worker) {
  const actual = await worker.evaluate(() => new Uint8Array(self.displayBytes).toBase64())
  assert.ok(Buffer.from(actual, 'base64').equals(bytes))
}

// Use a private, worker-created surface. No HTML entry, canvas element,
// event handlers, styles or app.mjs are loaded in this test.
async function independent(file, width, scale) {
  const { browser, page, server, url, errors, requests } = await launch({ width, height: 820 })
  try {
    await page.route(url + 'empty', route => route.fulfill({ contentType: 'text/plain', body: '' }))
    await page.goto(url + 'empty')
    await page.evaluate(async () => {
      new Worker('./worker.mjs', { type: 'module' })
      await window.instrumented()
    })
    const worker = coordinator(page)
    const pair = file === 'pair'
    const program = pair ? readFileSync('tests/pair.lua', 'utf8') : readFileSync('dist/browser/' + file + '.lua', 'utf8')
    const cursor = readFileSync('dist/browser/focus.lua', 'utf8')
    const start = { type: 'start', width, height: pair ? 40 : 820, scale, layout: file !== 'double', program, cursor }
    const frames = pair ? [
      [start, '', 320], [{ type: 'click', x: 160, y: 20 }, '', 320],
      [{ type: 'click', x: 20, y: 20 }, 'X', 320],
      [{ type: 'click', x: 270, y: 20 }, 'XY', 320],
      [{ type: 'resize', width: 400, height: 40 }, 'XY', 400]
    ] : [[start, '', width]]
    if (file === 'dashboard') {
      // Click the actual checkbox ink in a private Worker, including a miss
      // between the first two targets. No web host dispatches these events.
      for (const [key, tape] of [['c', 'c'], [null, 'c'], ['i', 'ci'], ['u', 'ciu'], ['u', 'ciuu']]) {
        frames.push([{ type: 'click', target: key }, tape, width])
      }
      if (width >= 720) {
        let tape = 'ciuu'
        for (const target of '24rr') frames.push([{ type: 'click', target }, tape += target, width])
      }
    }
    for (const [index, [event, tape, w]] of frames.entries()) {
      if ('target' in event) {
        const { x, y } = await page.evaluate(key => window.state.boxes.find(b => b.key === key), event.target || 'c')
        event.x = x + 22
        event.y = y + (event.target ? 22 : 46)
        delete event.target
      }
      const n = await page.evaluate(() => window.responses)
      await worker.evaluate(data => {
        if (data.type === 'start') data.surface = self.output = new OffscreenCanvas(1, 1)
        self.dispatchEvent(new MessageEvent('message', { data }))
      }, event)
      await page.waitForFunction(n => window.responses > n && !window.state.busy, n)
      const { call, state, count } = await page.evaluate(() => ({
        call: window.calls.at(-1), state: window.state, count: window.calls.length
      }))
      assert.equal(state.tape, tape)
      if (pair) {
        assert.equal(count, [1, 1, 2, 3, 4][index])
        assert.deepEqual(state.boxes.map(b => b.label), [index < 2 ? 'Count 1' : 'Count 2', index < 3 ? 'Count 3' : 'Count 4'])
        assert.equal(state.boxes[1].x - state.boxes[0].width, 20)
      }
      if (file === 'dashboard' && width >= 720) {
        const current = { ciuu2: 'Analytics', ciuu24: 'Team', ciuu24r: 'Analytics' }[tape] ?? 'Dashboard'
        assert.ok(state.boxes.some(b => b.label === current + ', current'))
        assert.equal(state.boxes.some(b => b.key === 'u'), current === 'Dashboard')
      }
      if (file === 'dashboard' && state.boxes.some(b => b.key === 'u')) {
        const n = [0, 1, 1, 2, 10, 0][index] ?? 0
        const [header, ...rows] = state.boxes.slice(state.boxes.findIndex(b => b.key === 'u'))
        const mode = n === 10 ? 'checked' : n ? 'mixed' : 'unchecked'
        assert.equal(header.label, `All documents, ${n} of 10 selected, ${mode}`)
        assert.equal(rows.filter(b => b.label.endsWith(', checked')).length, n)
        assert.equal(count, index + (index < 2 ? 1 : 0))
      }
      const name = file + '-' + scale + '-' + index
      const item = await inspect(worker, call, w, name)
      Object.assign(item, { tape, boxes: state.boxes, scale })
      const shot = await worker.evaluate(async () => {
        const png = await self.output.convertToBlob()
        return new Uint8Array(await png.arrayBuffer()).toBase64()
      })
      const png = Buffer.from(shot, 'base64')
      assert.equal(png.readUInt32BE(16), Math.ceil(w * scale))
      writeFileSync(out + name + '.png', png)
    }
    await verifyFont(worker)
    assert.ok(!requests.some(([, path]) => /html|css|app\.mjs/.test(path)))
    assert.equal(requests.filter(([, path]) => path === 'experiment.ttf').length, 1)
    assert.deepEqual(errors, [])
  } finally {
    server?.kill()
    await browser.close()
  }
}

async function verify(file, width, deviceScaleFactor) {
  const counter = file !== ''
  const { browser, page, server, url, errors, requests } =
    await launch({ width, height: 820 }, { deviceScaleFactor })
  try {
    await page.goto(url + file)
    await page.waitForFunction(() => window.state && !window.state.busy)
    const worker = coordinator(page)
    await verifyFont(worker)
    const [call, cursor] = await page.evaluate(() => [window.calls[0], window.cursor])
    const name = counter ? 'counter' : 'dashboard-' + width
    const item = await inspect(worker, call, width, name)
    item.deviceScaleFactor = deviceScaleFactor
    compare(cursor)
    const stage = page.locator('canvas')
    assert.deepEqual(await page.evaluate(() => Array.from(document.body.children, n => n.tagName)), ['CANVAS'])
    assert.equal(await page.locator('style,link,[style]:not(canvas),canvas > *').count(), 0)
    // The host may only size the single output surface and keep its
    // origin fixed while a narrower layout is in flight.
    const surface = await stage.evaluate(c => ({
      style: Array.from(c.style).sort(), width: c.offsetWidth, height: c.offsetHeight,
      pixels: [c.width, c.height]
    }))
    assert.deepEqual(surface.style, ['height', 'max-width', 'object-fit', 'object-position', 'width'])
    assert.equal(surface.width, width)
    assert.deepEqual(surface.pixels, [width, surface.height].map(n => Math.round(n * deviceScaleFactor)))
    assert.deepEqual(await worker.evaluate(() => self.transform),
      [deviceScaleFactor, 0, 0, deviceScaleFactor, 0, 0])
    item.surface = surface
    assert.equal(requests.filter(([, path]) => path === 'experiment.ttf').length, 1)
    await page.context().setOffline(true)
    const capture = async suffix => {
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
      return stage.screenshot({ path: out + name + suffix + '.png' })
    }
    const before = await capture('')
    if (deviceScaleFactor === 1) {
      // Remove only the display face. Keep all codepoints and positions.
      const initial = await worker.evaluate(() => self.draws.map(a => a.slice(0, 3)))
      await page.keyboard.press('f')
      await page.waitForFunction(() => !window.state.display)
      const after = await capture('-no-font')
      assert.ok(!before.equals(after))
      assert.equal(await worker.evaluate(() => self.fonts.size), 0)
      assert.deepEqual(await worker.evaluate(() => self.draws.map(a => a.slice(0, 3))), initial)
      assert.equal(await page.evaluate(() => window.calls.length), 1)
      await page.keyboard.press('f')
      await page.waitForFunction(() => window.state.display)
      assert.ok(before.equals(await capture('-restored')))
      await page.keyboard.press('Tab')
      await page.waitForFunction(() => window.state.focus)
      const focused = await capture('-focus')
      assert.ok(!before.equals(focused))
      const box = await page.evaluate(() => window.state.boxes[0])
      const extra = await worker.evaluate(n => self.draws.slice(n), initial.length)
      assert.equal(extra.length, cursor.glyphs.length - 1)
      for (const [i, [cp, x, y]] of extra.entries()) {
        const [gid, , , dx, dy] = cursor.glyphs[i + 1]
        assert.equal(cmap[cp], gid)
        assert.ok(Math.abs(x - box.x - (box.width - 24) / 2 - dx / 16) < 0.001)
        assert.ok(Math.abs(y - box.y - box.height - cursor.glyphs[0][4] / 16 + dy / 16) < 0.001)
      }
      // Chromium headless shell keeps its page focused across tab changes.
      // Exercise the same raw blur input as the browser host.
      await page.evaluate(() => window.dispatchEvent(new Event('blur')))
      await page.waitForFunction(() => !window.state.focus)
      assert.ok(before.equals(await capture('-blur')))
      await page.keyboard.press('Enter')
      await page.keyboard.press('w')
      await page.waitForFunction(() => window.state.disable && !window.state.busy)
      const disabled = await page.evaluate(() => window.calls.at(-1))
      assert.equal(disabled.input, call.input)
      assert.equal(disabled.disable, true)
      assert.equal(compare(disabled).native.status, 2)
      assert.deepEqual(await worker.evaluate(() => [self.fonts.size, self.draws.length]), [1, 0])
      assert.equal(await page.evaluate(() => window.state.boxes.length), 0)
      await capture('-no-wasm')
      Object.assign(item, { focusGlyphs: extra.length, blurRestored: true, fontOffSamePositions: true,
        fontRestored: true, wasmOffGlyphs: 0 })
    } else {
      await action(page, 'w')
      await page.waitForFunction(() => !window.state.busy && window.state.tape === 'w')
      await inspect(worker, await page.evaluate(() => window.calls.at(-1)), width, name + '-week')
      await capture('-week')
    }
    assert.deepEqual(errors, [])
  } finally {
    await browser.close()
    server?.kill()
  }
}

await independent('pair', 320, 1)
await independent('dashboard', 1280, 1.25)
await independent('dashboard', 390, 1.5)
await independent('double', 480, 2)
await verify('', 1440, 1)
await verify('counter.html', 1360, 1)
await verify('', 1280, 1.25)
await verify('', 390, 2)
writeFileSync(out + 'summary.json', JSON.stringify({ sha256, cases }, null, 2))
