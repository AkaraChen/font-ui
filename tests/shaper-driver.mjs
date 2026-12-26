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

  // Observe the raw boundary, independently of the page's debug readout.
  await page.addInitScript(() => {
    window.calls = []
    window.hits = []
    // Keep references, without altering the buffer or the FontFace.
    window.FontFace = new Proxy(FontFace, {
      construct(ctor, args) {
        window.displayBytes = args[1]
        return Reflect.construct(ctor, args)
      }
    })
    for (const type of ['click', 'keydown']) {
      document.addEventListener(type, event => {
        const row = event.target.closest('[data-row]')?.dataset.row
        if (row && (type === 'click' || ['Enter', ' '].includes(event.key))) {
          window.hits.push(type === 'click'
            ? { row, action: type, x: event.clientX, y: event.clientY }
            : { row, action: event.code })
        }
      }, true)
    }
    window.Worker = class extends Worker {
      // Delay delivery to the application, never substitute a response.
      set onmessage(listener) {
        super.onmessage = event => {
          if (!window.hold) return listener.call(this, event)
          window.hold = false
          window.release = () => listener.call(this, event)
        }
      }

      postMessage(data, ...args) {
        const call = { ...data }
        call.started = performance.now()
        window.calls.push(call)
        this.addEventListener('message', ({ data }) => {
          call.glyphs = data.result?.glyphs ?? []
          call.metrics = data.result?.metrics
          call.upem = data.result?.upem
          call.received = performance.now()
          if (data.display) window.shaperBytes = data.display
          call.ms = data.ms
        }, { once: true })
        super.postMessage(data, ...args)
      }
    }
  })
  return { server, url, browser, page, requests, errors }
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
