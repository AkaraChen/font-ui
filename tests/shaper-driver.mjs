import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { once } from 'node:events'
import { chromium } from 'playwright'

export const suite = 'dist/shaper/wide/complete/'

export async function launch(viewport, options = {}) {
  const server = process.env.PREVIEW
    ? null
    : spawn('python3', ['-u', '-m', 'http.server', '0', '--bind', '127.0.0.1', '--directory', 'dist/browser'])
  const url = process.env.PREVIEW ||
    'http://127.0.0.1:' + String((await once(server.stdout, 'data'))[0]).match(/port (\d+)/)[1] + '/'
  const browser = await chromium.launch()
  const page = await browser.newPage({ viewport, ...options })
  const requests = [], errors = []
  page.on('request', request => requests.push([request.method(), request.url().slice(url.length)]))
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })

  // Pause only startup, so the real coordinator can be instrumented before
  // its nested worker sees the first request. Neither module is substituted.
  let ready
  const started = new Promise(resolve => { ready = resolve })
  await page.exposeFunction('instrumented', () => started)
  page.on('worker', async worker => {
    if (!worker.url().endsWith('/worker.mjs')) return
    await worker.evaluate(() => {
      self.draws = []
      self.ops = {}
      const proto = OffscreenCanvasRenderingContext2D.prototype
      for (const key of Object.getOwnPropertyNames(proto)) {
        const original = Object.getOwnPropertyDescriptor(proto, key).value
        if (typeof original !== 'function' || key === 'constructor') continue
        proto[key] = function (...args) {
          self.ops[key] = 1 + (self.ops[key] || 0)
          if (key === 'setTransform') self.transform = args
          if (key === 'clearRect') self.draws = []
          if (key === 'fillText') self.draws.push([args[0].codePointAt(0), args[1], args[2], this.font])
          return original.apply(this, args)
        }
      }
      self.FontFace = new Proxy(FontFace, {
        construct(ctor, args) {
          self.displayBytes = args[1]
          return Reflect.construct(ctor, args)
        }
      })
      self.Worker = class extends Worker {
        postMessage(data, ...args) {
          this.call = { ...data, started: performance.now() }
          super.postMessage(data, ...args)
        }
        set onmessage(listener) {
          super.onmessage = event => {
            const { result, display, ms } = event.data
            if (display) self.shaperBytes = display
            const call = { ...this.call, glyphs: result?.glyphs ?? [], metrics: result?.metrics,
              upem: result?.upem, ms, received: performance.now() }
            self.postMessage({ probe: call })
            if (!self.hold) return listener.call(this, event)
            self.hold = false
            self.resume = () => listener.call(this, event)
            self.postMessage({ held: true })
          }
        }
      }
      self.addEventListener('message', ({ data }) => {
        if (data.type === 'barrier') self.postMessage({ drained: true })
        if (data.type === 'hold') self.hold = true
        if (data.type === 'release') self.resume()
      })
    })
    ready()
  })
  await page.addInitScript(() => {
    window.calls = []
    window.hits = []
    window.responses = 0
    window.Worker = class extends Worker {
      constructor(...args) {
        super(...args)
        window.ui = this
        this.addEventListener('message', ({ data }) => {
          if (data.drained) window.drained = true
          else if (data.probe) {
            if (data.probe.input.endsWith('--@24x1:')) window.cursor = data.probe
            else window.calls.push(data.probe)
          } else if (data.held) {
            window.release = () => {
              this.postMessage({ type: 'release' })
              delete window.release
            }
          } else {
            window.state = data
            window.responses++
            if (data.action) window.hits.push({ row: data.action, ...data.event })
          }
        })
      }
      async postMessage(data, ...args) {
        if (data.type === 'start') await window.instrumented()
        super.postMessage(data, ...args)
      }
    }
  })
  return { server, url, browser, page, requests, errors }
}

export function coordinator(page) {
  return page.workers().find(worker => worker.url().endsWith('/worker.mjs'))
}

// Account only for the browser's own baseline below the output surface.
export async function availableHeight(page) {
  const gap = await page.evaluate(() => {
    const surface = document.querySelector('canvas').getBoundingClientRect()
    return document.body.getBoundingClientRect().bottom - surface.bottom
  })
  assert.ok(gap >= 0 && gap <= 10)
  return page.viewportSize().height - gap
}

export async function settle(page, input) {
  await page.waitForFunction(s => !window.state?.busy && window.calls.at(-1)?.input === s,
    input, { timeout: 15000 })
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  return page.evaluate(() => window.state)
}

export async function command(page, type, program) {
  await page.evaluate(({ type, program }) => {
    window.ui.postMessage({ type, program })
  }, { type, program })
}

export async function action(page, key, tap = false) {
  const { x, y } = await page.evaluate(key => {
    const { x, y, width, height } = window.state.boxes.find(b => b.key === key)
    if (y < scrollY || y + height > scrollY + innerHeight) scrollTo(0, y - innerHeight / 2)
    return { x: x + width / 2, y: y + height / 2 - scrollY }
  }, key)
  if (tap) await page.touchscreen.tap(x, y)
  else await page.mouse.click(x, y)
}

export async function focus(page, key) {
  const n = await page.evaluate(key => {
    const b = window.state.boxes
    const index = b.findIndex(box => box.key === key)
    if (index === -1) throw Error(key)
    return (index - b.findIndex(box => box.key === window.state.focus) + b.length) % b.length
  }, key)
  for (let i = 0; i < n; i++) await page.keyboard.press('Tab')
  await page.waitForFunction(k => window.state.focus === k, key)
}

export async function idleCommand(page, type, program) {
  const count = await page.evaluate(() => window.calls.length)
  await command(page, type, program)
  await page.waitForFunction(n => !window.state.busy && window.calls.length > n, count)
}

export function compare(call) {
  const { disable } = call
  const font = suite + (disable ? 'without.ttf' : 'experiment.ttf')
  const native = spawnSync('dist/shaper/shape-deep-16384', [font, 'wasm'], {
    input: call.input, encoding: 'utf8'
  })
  assert.equal(native.status, disable ? 2 : 0, native.stderr.slice(-300))
  const labels = []
  const reference = native.stdout.trim().split('\n').filter(Boolean).map(line => {
    const [glyph, ...fields] = line.split(' ')
    const match = glyph.match(/^line(\d)\.([A-F0-9]{4})$/)
    if (match) {
      const [, row, hex] = match
      labels[row] = (labels[row] ?? '') + (hex === '2500' ? ' ' : String.fromCodePoint(parseInt(hex, 16)))
    }
    return fields.map(Number)
  })
  assert.deepEqual(call.glyphs, reference)
  return { native, labels }
}
