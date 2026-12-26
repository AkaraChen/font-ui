import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { launch, suite, compare } from './shaper-driver.mjs'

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

// Chromium reports the fonts used for child text, up to two levels deep.
// Query the direct spans and the spans inside each focusable group.
async function fonts(cdp) {
  const { root } = await cdp.send('DOM.getDocument', { depth: 0 })
  const { nodeIds } = await cdp.send('DOM.querySelectorAll', {
    nodeId: root.nodeId, selector: '#output .typeset, #output [data-row]'
  })
  const used = {}
  for (const nodeId of nodeIds) {
    const { fonts } = await cdp.send('CSS.getPlatformFontsForNode', { nodeId })
    for (const f of fonts) {
      const key = (f.isCustomFont ? 'custom/' : 'system/') + f.postScriptName
      used[key] = (used[key] ?? 0) + f.glyphCount
    }
  }
  return used
}

const cases = []
async function verify(file, width, deviceScaleFactor) {
  const counter = file !== ''
  const { browser, page, server, url, errors, requests } =
    await launch({ width, height: 820 }, { deviceScaleFactor })
  try {
    const cdp = await page.context().newCDPSession(page)
    await cdp.send('DOM.enable')
    await cdp.send('CSS.enable')
    await page.goto(url + file)
    let count = 0
    const stage = page.locator('#output')
    async function record(name) {
      await page.waitForFunction(n => window.calls.length === n &&
        !document.querySelector('#enabled').disabled, ++count, { timeout: 15000 })
      const state = await page.evaluate(async () => {
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
        const now = performance.now()
        const frame = document.querySelector('#output .typeset')
        const { x, y, width, height } = frame.getBoundingClientRect()
        return {
          call: window.calls.at(-1), now, width, height, zoom: getComputedStyle(document.body).zoom,
          forbidden: document.querySelectorAll('svg,canvas,img,picture,object,embed').length,
          text: Array.from(frame.querySelectorAll('span'), span => {
            const b = span.getBoundingClientRect()
            return [span.textContent.codePointAt(0), b.x - x, b.y - y]
          })
        }
      })
      const { call, text } = state
      const { native } = compare(call)
      assert.equal(state.forbidden, 0)
      const [marker, , , w, h] = call.glyphs[0]
      const scale = state.width / (counter ? 11400 : w)
      const expected = call.glyphs.filter(([gid]) => counter || gid !== marker)
      assert.equal(text.length, expected.length)
      assert.ok(text.length > 0)
      assert.ok(Math.abs(state.height - scale * (counter ? 6150 : -h)) < 0.1)
      let pen = 0, maxError = 0
      for (const [i, [gid, , advance, dx, dy]] of expected.entries()) {
        const [cp, x, y] = text[i]
        assert.equal(cmap[cp], gid)
        assert.ok(cp >= 0xe000 && cp <= 0xf8ff)
        maxError = Math.max(maxError, Math.abs(x - (pen + dx) * scale),
          Math.abs(y - ((counter ? 1750 : 0) - dy) * scale))
        pen += advance
      }
      assert.ok(maxError < 0.1, 'position error ' + maxError)
      const used = await fonts(cdp)
      assert.deepEqual(used, { 'custom/LuaUI-Regular': text.length })
      const screenshot = await stage.screenshot({ path: out + name + '.png' })
      const item = { name, width, deviceScaleFactor, zoom: state.zoom, used, maxError, records: call.glyphs.length,
        shapeMs: call.ms, toFrameMs: Math.round(state.now - call.started),
        sinceNavigationMs: Math.round(state.now), timeAfterWorkerMs: Math.round(state.now - call.received) }
      cases.push(item)
      console.log(item)
      writeFileSync(out + name + '.json', JSON.stringify(state))
      writeFileSync(out + name + '.glyphs', native.stdout)
      return screenshot
    }

    const name = counter ? 'counter' : 'dashboard-' + width
    const before = await record(name)
    const actual = await page.evaluate(() => {
      if (window.shaperBytes !== window.displayBytes) return null
      return new Uint8Array(window.displayBytes).toBase64()
    })
    assert.ok(actual && Buffer.from(actual, 'base64').equals(bytes))
    assert.equal(requests.filter(([, path]) => path === 'experiment.ttf').length, 1)
    await page.context().setOffline(true)
    if (deviceScaleFactor === 1) {
      const current = cases.at(-1)
      // Change only document.fonts. Keep both the text nodes and the shape.
      await page.evaluate(() => {
        window.saved = document.querySelector('#output .typeset')
        document.querySelector('#display').click()
      })
      const after = await stage.screenshot({ path: out + name + '-no-font.png' })
      assert.ok(!before.equals(after))
      current.withoutFont = await fonts(cdp)
      assert.ok(!Object.keys(current.withoutFont).some(k => k.startsWith('custom/')))
      assert.ok(await page.evaluate(() => window.calls.length === 1 &&
        window.saved === document.querySelector('#output .typeset') &&
        document.querySelector('#enabled').checked && !document.fonts.size))
      await page.evaluate(() => document.querySelector('#display').click())
      assert.ok(before.equals(await stage.screenshot()))
      if (!counter) {
        await page.evaluate(() => { document.body.style.zoom = '125%' })
        await record('zoom-125')
        await page.locator('[data-row=t]').click()
        await record('zoom-125-month')
        await page.evaluate(() => { document.body.style.zoom = '150%' })
        await record('zoom-150-month')
        assert.match(await page.locator('[data-row=t]').getAttribute('aria-label'), /selected/)
      }
      await page.evaluate(() => document.querySelector('#enabled').click())
      await page.waitForFunction(() => !document.querySelector('#enabled').disabled)
      const disabled = await page.evaluate(() => window.calls.at(-1))
      assert.equal(disabled.disable, true)
      assert.equal(compare(disabled).native.status, 2)
      assert.equal(await stage.locator('*').count(), 0)
      assert.equal(await page.evaluate(() => document.fonts.size), 1)
      await page.screenshot({ path: out + name + '-no-wasm.png' })
    } else {
      await page.locator('[data-row=w]').click()
      await record(name + '-week')
    }
    assert.deepEqual(errors, [])
  } finally {
    await browser.close()
    server?.kill()
  }
}

await verify('', 1440, 1)
await verify('counter.html', 1360, 1)
await verify('', 1280, 1.25)
await verify('', 390, 2)
writeFileSync(out + 'summary.json', JSON.stringify({ sha256, cases }, null, 2))
