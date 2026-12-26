// PREVIEW=http://.../ OUT=test-results/before node tests/selection-latency.mjs
// Test-only probes. Nothing in the application knows about this clock or workload.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { action, compare, coordinator, suite } from './shaper-driver.mjs'

const { PREVIEW, BASE, OUT = 'test-results/latency' } = process.env
assert.ok(PREVIEW?.endsWith('/'))
mkdirSync(OUT, { recursive: true })
const digest = bytes => createHash('sha256').update(bytes).digest('hex')
const median = values => {
  const sorted = values.toSorted((a, b) => a - b)
  return (sorted[(sorted.length - 1) >> 1] + sorted[sorted.length >> 1]) / 2
}

async function measure(width, burst) {
  const gutter = burst && width === 320
  const touch = !burst && width === 320
  const viewport = { width, height: width === 320 ? 844 : 820 }
  const browser = await chromium.launch({ ignoreDefaultArgs: gutter ? ['--hide-scrollbars'] : [] })
  try {
    const page = await browser.newPage({ viewport, hasTouch: touch })
    const requests = [], errors = [], samples = []
    page.on('request', r => requests.push(r.url().slice(PREVIEW.length)))
    page.on('pageerror', e => errors.push(e.message))
    // Retain references for comparison after the run. Never serialize
    // glyphs to the main thread while measuring or intercept canvas calls.
    let ready
    const started = new Promise(resolve => { ready = resolve })
    await page.exposeFunction('instrumented', () => started)
    page.on('worker', async worker => {
      if (!worker.url().endsWith('/worker.mjs')) return
      await worker.evaluate(() => {
        self.timings = []
        self.outputs = []
        self.Worker = class extends Worker {
          postMessage(data, ...args) {
            this.sent = performance.now()
            this.input = data.input
            super.postMessage(data, ...args)
          }
          set onmessage(listener) {
            super.onmessage = event => {
              const { result, ms } = event.data
              self.timings.push({ input: this.input.split('--@').at(-1), shape: ms, glyphs: result?.glyphs.length,
                roundTrip: performance.now() - this.sent })
              self.outputs.push({ input: this.input, glyphs: result.glyphs })
              return listener.call(this, event)
            }
          }
        }
      })
      ready()
    })
    await page.addInitScript(type => {
      window.starts = [0]
      window.hits = []
      window.frames = {}
      addEventListener(type, e => starts.push(e.timeStamp), { capture: true, passive: true })
      window.Worker = class extends Worker {
        async postMessage(data, ...args) {
          if (data.type === 'start') await window.instrumented()
          super.postMessage(data, ...args)
        }
        constructor(...args) {
          super(...args)
          this.addEventListener('message', ({ data }) => {
            const now = performance.now()
            window.state = data
            if (data.action) hits.push({ key: data.action, at: now })
            if (data.busy || data.action || !data.boxes.length) return
            requestAnimationFrame(() => requestAnimationFrame(() => {
              frames[data.tape] = { commit: now, twoFrames: performance.now(), state: data }
            }))
          })
        }
      }
    }, touch ? 'touchstart' : 'click')
    const font = page.waitForResponse(PREVIEW + 'experiment.ttf')
    const response = await page.goto(PREVIEW)
    const sha256 = digest(await (await font).body())
    assert.equal(sha256, digest(readFileSync(suite + 'experiment.ttf')))
    let tape = '', offset = 0
    async function record(keys, selected, type) {
      for (const key of keys) await action(page, key, touch)
      tape += keys
      await page.waitForFunction(t => window.frames[t] && !state.busy && frames[t].state === state &&
        document.querySelector('canvas').width === document.documentElement.clientWidth, tape)
      const { commit, twoFrames, state, starts, hits, available } = await page.evaluate(t => ({
        ...frames[t], starts: starts.splice(0), hits: hits.splice(0), available: document.documentElement.clientWidth
      }), tape)
      const start = starts[0]
      assert.equal(starts.length, keys.length || 1)
      assert.equal(hits.map(h => h.key).join(''), keys)
      assert.equal(state.error, '')
      assert.equal(state.tape, tape)
      assert.ok(state.boxes.find(b => b.key === 'n').label.includes('selected'))
      const rows = state.boxes.slice(state.boxes.findIndex(b => b.key === 'u') + 1)
      assert.equal(rows.length, 10)
      assert.equal(rows.filter(b => b.label.endsWith(', checked')).map(b => b.key).join(''), selected)
      const mode = !selected ? 'unchecked' : selected.length === 10 ? 'checked' : 'mixed'
      const summary = state.boxes.find(b => b.key === 'u').label
      assert.equal(summary, 'All documents, ' + selected.length + ' of 10 selected, ' + mode)
      const calls = await coordinator(page).evaluate(n => self.timings.slice(n), offset)
      offset += calls.length
      if (keys) assert.deepEqual(calls.map(c => c.input.split(':')[1]),
        Array.from(keys, (_, i) => tape.slice(0, tape.length - keys.length + i + 1)))
      const file = width + '-' + (burst ? 'rapid' : 'single') + '-' + samples.length + '.png'
      const png = digest(await page.screenshot({ path: OUT + '/' + file }))
      const sample = { type, keys, tape, available, starts, hits, calls, commit: commit - start,
        twoFrames: twoFrames - start, hitToCommit: hits.length ? commit - hits[0].at : null,
        selected, summary, file, png }
      console.log(width, type, tape, sample.commit, sample.twoFrames, calls.map(c => c.shape))
      samples.push(sample)
    }
    await record('', '', 'navigation')
    const loaded = requests.length
    await page.context().setOffline(true)
    if (gutter) {
      assert.ok(samples[0].available < width)
      await record('m', '', 'expand')
    }
    await page.evaluate(() => scrollTo(0, state.boxes.find(b => b.key === 'u').y - 100))
    const all = 'cieadbghjk'
    if (burst) {
      for (let i = 0; i < 3; i++) {
        await record('u', all, 'prepare')
        await record('cic', 'ceadbghjk', 'burst')
      }
    } else {
      for (let i = 0; i < 2; i++) {
        for (const [k, rows] of [['c', 'c'], ['i', 'ci'], ['u', all], ['u', '']])
          await record(k, rows, touch ? 'touchstart' : 'click')
      }
    }
    assert.equal(requests.length, loaded)
    assert.deepEqual(errors, [])
    // Re-run the exact input of every frame, including intermediate hits,
    // in the independent Linux interpreter and compare every glyph field.
    const outputs = await coordinator(page).evaluate(() => self.outputs)
    assert.equal(outputs.length, offset)
    for (const call of outputs) compare(call)
    const hot = samples.filter(s => burst ? s.type === 'burst' : s.keys)
    const medians = Object.fromEntries(['commit', 'twoFrames', 'hitToCommit', 'shape', 'roundTrip'].map(k =>
      [k, median(hot.map(s => s[k] ?? s.calls.reduce((sum, c) => sum + c[k], 0)))]))
    return { viewport, gutter, burst, browser: browser.version(), sha: response.headers()['x-preview-commit'],
      sha256, requests, errors, nativeMatches: outputs.length, samples, medians }
  } finally {
    await browser.close()
  }
}
const results = []
for (const burst of [false, true]) {
  for (const width of [1440, 320]) {
    results.push(await measure(width, burst))
    writeFileSync(OUT + '/perf.json', JSON.stringify(results, null, 2))
  }
}

if (BASE) {
  const reference = JSON.parse(readFileSync(BASE + '/perf.json'))
  const identity = runs => runs.map(({ viewport, gutter, burst, browser, sha256, samples }) => ({
    viewport, gutter, burst, browser, sha256,
    frames: samples.map(({ type, tape, available, selected, summary, png }) =>
      ({ type, tape, available, selected, summary, png }))
  }))
  assert.deepEqual(identity(results), identity(reference))
  console.log('Same inputs, font, selection and viewport screenshots.')
}
