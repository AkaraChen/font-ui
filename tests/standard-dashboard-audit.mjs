import assert from 'node:assert/strict'
import { readFileSync, writeFileSync } from 'node:fs'

// A busy runner can still be advancing through layout at the usual
// startup timeout. Limit both the gap between distinct progress messages
// and the whole startup. A progress message is never a completed frame.
export async function firstFrame(page, stall, timeout = 300000) {
  const start = await page.evaluate(() => performance.now())
  const ready = await page.waitForFunction(({ start, stall }) => {
    if (seen.length || document.querySelector('main.retry')) return 'ready'
    if (performance.now() - Math.max(start, window.lastAdvance || 0) >= stall) return 'stalled'
    return false
  }, { start, stall }, { timeout })
  assert.equal(await ready.jsonValue(), 'ready', 'Startup stopped advancing')
  assert.ok(await page.evaluate(() => seen.length > 0 && !seen[0].error), 'Startup failed')
}

// Install before navigation. Fail at the boundary of any new execution
// realm, so a hidden/offscreen probe cannot run before a worker hook.
export async function instrument(page) {
  page.on('worker', (worker) => assert.fail('Unexpected worker ' + worker.url()))
  await page.addInitScript(() => {
    window.calls = []
    function reject(name) {
      calls.push(name)
      throw Error('Forbidden ' + name)
    }
    for (const name of [
      'Worker',
      'SharedWorker',
      'OffscreenCanvas',
      'HTMLCanvasElement',
      'CanvasRenderingContext2D',
      'OffscreenCanvasRenderingContext2D'
    ]) {
      const cls = globalThis[name]
      if (!cls) continue
      globalThis[name] = new Proxy(cls, { construct: () => reject(name) })
      for (const method of Object.getOwnPropertyNames(cls.prototype)) {
        const d = Object.getOwnPropertyDescriptor(cls.prototype, method)
        if (typeof d.value === 'function' && method !== 'constructor')
          Object.defineProperty(cls.prototype, method, { ...d, value: () => reject(name + '.' + method) })
      }
    }
    for (const [method, i] of [
      ['createElement', 0],
      ['createElementNS', 1]
    ]) {
      const original = Document.prototype[method]
      Document.prototype[method] = function (...args) {
        if (/(^|:)(canvas|svg)$/i.test(args[i])) reject(method)
        return original.apply(this, args)
      }
    }
    if (typeof WebAssembly !== 'undefined') reject('WebAssembly available at load')
    window.seen = []
    const milestones = new Set()
    window.probes = []
    window.queries = new Map()
    window.widths = new Map()
    window.framesChecked = 0
    let first,
      presented = '',
      record
    addEventListener('presentation', ({ detail: d }) => {
      const n = document.querySelector('main').firstChild
      first ||= n
      if (first !== n || n.nodeType !== Node.TEXT_NODE) reject('node replaced')
      if (!d.error) {
        presented = n.data
        window.displayed = d
      }
      if (d.pending) {
        window.loading = performance.now()
        if (!seen.length && !milestones.has(d.message ?? n.data)) {
          milestones.add(d.message ?? n.data)
          window.lastAdvance = loading
        }
      } else if (!d.repositioned) seen.push({ ...structuredClone(d), at: performance.now() })
    })
    requestAnimationFrame(function check() {
      if (first) {
        if (first.data !== presented || !first.isConnected) reject('uncommitted text painted')
        framesChecked++
      }
      requestAnimationFrame(check)
    })
    // Observe the actual DOM input and independent cluster advances.
    // These hooks never supply or alter any input, result or metric.
    const read = Range.prototype.getBoundingClientRect
    Range.prototype.getBoundingClientRect = function () {
      const rect = read.call(this)
      const n = this.startContainer
      if (n.parentElement?.localName !== 'main' || (first && n !== first)) reject('other measurement node')
      if (this.startOffset === 0) {
        const s = n.data
        const payload = s.replace(/^[\u01b2\u01b3\ue811\ue814]+/, '')
        const input = payload.replace(/[\u01b0\ue813]+$/, '')
        record = undefined
        if (s.startsWith('\u01b2') || s.startsWith('\ue811')) {
          record = { input, prefix:s.slice(0,s.length-payload.length), cells: s.length - payload.length, fuel: payload.length - input.length, marks: [] }
          if (s.startsWith('\u01b2')) {
            const [source, event] = input.split(/[\u0100\u01b4]/)
            if (input.includes('\u01b4')) {
              const fields = event.slice(0,-1).split('\u01b5').slice(1)
              record.args = fields.map(s => new TextDecoder().decode(Uint8Array.from(s,c => c.charCodeAt(0)-0x1e00)))
            }
            record.source = source.replace(/[\u01a0-\u01a4]/g, (c) => '\n\r\t\v\f'[c.charCodeAt(0) - 0x1a0])
            record.event = event
            probes.push(record)
          } else queries.set(input, record)
        } else widths.set(s, rect.width)
      }
      if (record) {
        if (!this.startOffset) record.start = rect.width
        else if (rect.width === 130) record.end = rect.width
        else if (this.endOffset === this.startOffset + 2) {
          const word = Math.round(rect.width) - 131
          record.marks.push(word & 127)
          if (word >> 7 === 129) record.end = 130
          else record.marks.push(word >> 7)
        } else record.marks.push(rect.width - 1)
      }
      return rect
    }
  })
}

export async function audit(page) {
  const snapshot = await page.evaluate(() => ({
    wasm: typeof WebAssembly,
    calls,
    framesChecked,
    elements: [...document.body.querySelectorAll('*')].map((e) => e.tagName),
    nodes: [...document.querySelector('main').childNodes].map((n) => n.nodeType)
  }))
  assert.equal(snapshot.wasm, 'undefined')
  assert.deepEqual(snapshot.calls, [])
  assert.deepEqual(snapshot.elements, ['MAIN'])
  assert.deepEqual(snapshot.nodes, [3])
  assert.ok(snapshot.framesChecked > 0)
  assert.equal(page.workers().length, 0)
  return snapshot
}

export async function fonts(page) {
  const session = await page.context().newCDPSession(page)
  await session.send('DOM.enable')
  await session.send('CSS.enable')
  const { root } = await session.send('DOM.getDocument')
  const { nodeId } = await session.send('DOM.querySelector', { nodeId: root.nodeId, selector: 'main' })
  const { fonts } = await session.send('CSS.getPlatformFontsForNode', { nodeId })
  await session.detach()
  return fonts
}

export async function controls(page, dir) {
  const results = {}
  // Minimal segmentation and length probes. Browser cutoffs can move.
  // Only the framed, same-script run is a cross-version requirement.
  const boundaries = await page.evaluate(() => {
    const n = document.querySelector('main').firstChild,
      frame = n.data,
      r = new Range()
    const placed = n.parentElement.classList.contains('placed')
    n.parentElement.classList.remove('placed')
    const sample = (prefix, size, payload) => {
      n.data = prefix.repeat(size) + payload
      const data = []
      for (let i = 0; i < size; i++) {
        r.setStart(n, i)
        r.setEnd(n, i + 1)
        const w = r.getBoundingClientRect().width
        if (!w) break
        data.push(w)
        if (w === 130) break
      }
      return { cells: size, read: data.length, head: data.slice(0, 4), end: data.at(-1) }
    }
    const short = '\ue800\ue802\ue840\ue801'
    const result = {
      mixed: sample('\u01b2', 32, short),
      same: sample('\ue811', 32, short),
      unpaged: sample('\ue811', 2600, '\ue800\uf301\ue801' + '\ue813'.repeat(4096)),
      page: sample('\ue811', 66, '\ue800\uf301\uf380\ue801' + '\ue813'.repeat(256)),
      css: getComputedStyle(n.parentElement).whiteSpace
    }
    n.data = frame
    n.parentElement.classList.toggle('placed', placed)
    return result
  })
  assert.deepEqual(boundaries.same.head, [129, 98, 130])
  assert.equal(boundaries.page.end, 130)
  assert.equal(boundaries.css, 'pre')
  writeFileSync(dir + 'boundaries.json', JSON.stringify(boundaries, null, 2))
  // Same real mount and input in all cases. Switch only the font.
  for (const which of ['no-font', 'no-GSUB', 'no-GPOS', 'no-COLR']) {
    const bytes = which === 'no-font' ? '' : readFileSync(dir + which + '.ttf', 'base64')
    const first = await page.evaluate(
      async ([name, bytes]) => {
        const main = document.querySelector('main')
        if (bytes)
          document.fonts.add(
            await new FontFace(
              name,
              Uint8Array.from(atob(bytes), (c) => c.charCodeAt(0))
            ).load()
          )
        main.style.fontFamily = bytes ? name : 'monospace'
        const n = main.firstChild,
          frame = n.data,
          r = new Range()
        const { prefix, input, fuel } = probes[0]
        const placed = main.classList.contains('placed')
        main.classList.remove('placed')
        n.data = prefix + input + '\u01b0'.repeat(fuel)
        r.setStart(n, 0)
        r.setEnd(n, 1)
        const width = r.getBoundingClientRect().width
        n.data = frame
        main.classList.toggle('placed', placed)
        return width
      },
      [which, bytes]
    )
    results[which] = { first, fonts: await fonts(page) }
    if (which === 'no-font' || which === 'no-GSUB') assert.notEqual(first, 129)
    else assert.equal(first, 129)
    await page.screenshot({ path: dir + which + '.png' })
  }
  writeFileSync(dir + 'controls.json', JSON.stringify(results, null, 2))
  await page.evaluate(() => {
    document.querySelector('main').style.fontFamily = 'Standard'
  })
  return results
}

// A legacy declarative toggle must still work when pasted into the same
// surface. The actual Dashboard has already emitted complete Lua snapshots.
export async function legacyToggle(page) {
  const prior = await page.evaluate(() => [...queries.keys()].map(k => k.codePointAt(0)-0xf9100))
  assert.ok(!prior.includes(7) && !prior.includes(27), 'Dashboard requested a legacy channel operation')
  return 'legacy\x1flocal id=""\nAction("Z", function() id="Z" end)\n' +
    'return function() return Row {channel="extra", listen="Z", toggle=id} end'
}

// Paste the same fifth component with and without a condition on its root.
export const extra = `new\x1flocal caption = "Incoming"
Action("Y", function() caption = "Archived" end)
return function()
  return Column { port="cards", bind="extraZ", onClick="Z", padding=12, fill="shade",
    Row { gap=9, Text(caption,"title"), Text("48","large") },
    Column { below="720", Text("Compact") },
    Column { above="720", Text("Expanded") } }
end`
export const handler = `switch\x1flocal id = ""
Action("Z", function() id = "Z" end)
return function() return Row { channel="extra", listen="Z", toggle=id } end`
