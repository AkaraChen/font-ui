// Exercise the shipped engine directly in a Worker, without the UI watchdog.
// Observe the module instances, never adjust their budgets.
import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { compare, launch } from './shaper-driver.mjs'

const { browser, page, server, url, errors } = await launch({ width: 320, height: 844 })
try {
  await page.route(url + 'empty', route => route.fulfill({ contentType: 'text/plain', body: '' }))
  await page.route(url + 'probe.mjs', route => route.fulfill({
    contentType: 'text/javascript',
    body: `
      import create from './engine.mjs'
      const [engine, bytes] = await Promise.all([
        create(), fetch('./experiment.ttf').then(r => r.arrayBuffer())
      ])
      const font = engine._malloc(bytes.byteLength)
      engine.HEAPU8.set(new Uint8Array(bytes), font)
      const seen = new WeakSet()
      const instances = []
      let attempts = 0
      const original = WebAssembly.Instance
      WebAssembly.Instance = class extends original {
        constructor(...args) {
          super(...args)
          const { memory, fuel } = this.exports
          instances.push({ fresh: !seen.has(memory), bytes: memory.buffer.byteLength, fuel })
          seen.add(memory)
        }
        get exports() {
          const e = super.exports
          return { ...e, shape(...args) {
            instances.at(-1).limit = e.fuel.value
            return e.shape(...args)
          } }
        }
      }
      self.onmessage = ({ data: { input, disable, fallback } }) => {
        if (fallback) {
          // Simulate an engine that cannot instantiate the metered module.
          WebAssembly.Instance = class { constructor() { attempts++; throw new Error('test fallback') } }
        }
        const text = new TextEncoder().encode(input)
        const ptr = engine._malloc(text.length)
        engine.HEAPU8.set(text, ptr)
        const start = performance.now()
        const result = engine._shape(font, bytes.byteLength, ptr, text.length, disable)
        const ms = performance.now() - start
        engine._free(ptr)
        const calls = instances.splice(0).map(({ fresh, bytes, limit, fuel }) => ({ fresh, bytes, limit, left: fuel.value }))
        postMessage({ ms, calls, attempts, glyphs: result ? JSON.parse(engine.UTF8ToString(result)).glyphs : null })
      }
      postMessage('ready')
    `
  }))
  await page.goto(url + 'empty')
  await page.evaluate(() => new Promise((resolve, reject) => {
    window.probe = new Worker('./probe.mjs', { type: 'module' })
    probe.onerror = e => reject(Error(e.message))
    probe.onmessage = () => resolve()
  }))
  await page.context().setOffline(true)
  const rows = []
  async function shape(name, input, options = {}) {
    const { ms, calls, attempts, glyphs } = await page.evaluate(data => new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(Error('meter did not stop the module')), 15000)
      probe.onmessage = ({ data }) => { clearTimeout(timer); resolve(data) }
      probe.postMessage(data)
    }), { input, ...options })
    assert.equal(calls.length, options.disable || options.fallback ? 0 : 1)
    assert.equal(attempts, options.fallback ? 1 : 0)
    if (calls.length) {
      // The pinned hb-limits.hh allowance for these ASCII inputs.
      assert.equal(calls[0].limit, Math.min(0x7fffffff, 2 ** 27 + input.length * 2 ** 22))
      assert.ok(calls[0].left < calls[0].limit)
      assert.ok(calls[0].fresh)
      assert.equal(calls[0].left < 0, Boolean(options.exhaust))
    }
    if (options.exhaust || options.disable) assert.equal(glyphs, null)
    else compare({ input, glyphs })
    rows.push({ name, ms, calls, glyphs: glyphs?.length ?? 0 })
    return glyphs
  }
  const input = readFileSync('tests/pair.lua', 'utf8') + '--@320x40:XY'
  const first = await shape('pair', input)
  await shape('dashboard', readFileSync('shaper/browser/site/dashboard.lua', 'utf8') + '--@305x840:mucic')
  await shape('disabled', input, { disable: true })
  await shape('loop', 'while true do end', { exhaust: true })
  assert.deepEqual(await shape('recover', input), first)
  assert.deepEqual(await shape('interpreter', input, { fallback: true }), first)
  assert.deepEqual(errors, [])
  mkdirSync('test-results/shaper', { recursive: true })
  writeFileSync('test-results/shaper/meter.json', JSON.stringify(rows, null, 2))
  console.log(rows)
} finally {
  await browser.close()
  server?.kill()
}
