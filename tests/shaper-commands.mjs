import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { action, command, compare, idleCommand, launch } from './shaper-driver.mjs'

const out = 'test-results/shaper/commands/'
mkdirSync(out, { recursive: true })
const pair = readFileSync('tests/pair.lua', 'utf8')
const viewport = { width: 1280, height: 820 }
const { page, browser, server, url, errors, requests } = await launch(viewport)
const key = k => page.keyboard.press(k)
const click = k => () => action(page, k)
const cases = {}

async function paste() {
  await page.evaluate(text => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', text)
    window.dispatchEvent(new ClipboardEvent('paste', { clipboardData }))
  }, pair)
}

// Hold an actual shaping result until the coordinator has received all
// input. A command must close the old targets before we release it.
async function check(name, start, during, expected, targets) {
  // A Worker message can arrive while the browser still shows the 300x150
  // placeholder or the previous program. Click only on the committed surface.
  await page.waitForFunction(() => {
    const canvas = document.querySelector('canvas')
    const [, , , w, h] = window.calls.at(-1).glyphs[0]
    return canvas.offsetWidth === w / 16 && canvas.offsetHeight === -h / 16
  })
  const offset = await page.evaluate(() => {
    window.reports = []
    window.drained = false
    window.ui.postMessage({ type: 'hold' })
    return window.calls.length
  })
  await start()
  await page.waitForFunction(() => window.release)
  const before = await page.evaluate(() => window.state)
  assert.ok(before.busy)
  await during()
  await command(page, 'barrier')
  await page.waitForFunction(() => window.drained)
  const held = await page.evaluate(() => window.state)
  assert.ok(held.busy)
  assert.equal(await page.evaluate(() => window.calls.length), offset + 1)
  assert.equal(held.focus, undefined)
  assert.deepEqual(held.boxes, [])
  await page.screenshot({ path: out + name + '-held.png' })
  await page.evaluate(() => window.release())
  await page.waitForFunction(() => !window.state.busy)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  const { calls, reports, state } = await page.evaluate(i => ({
    calls: window.calls.slice(i), reports: window.reports, state: window.state
  }), offset)
  const inputs = calls.map(call => {
    compare(call)
    return { input: call.input.split('--@').at(-1), pair: call.input.startsWith(pair),
      disable: call.disable, glyphs: call.glyphs.length }
  })
  cases[name] = { before, held, inputs, reports, state }
  await page.screenshot({ path: out + name + '.png' })
  writeFileSync(out + 'summary.json', JSON.stringify({ browser: browser.version(), viewport, cases }, null, 2))
  const histories = inputs.map(i => i.input.split(':')[1])
  console.log(name, histories, state.tape, targets)
  assert.deepEqual(histories, expected)
  assert.equal(state.tape, expected.at(-1))
  assert.equal(state.focus, undefined)
  assert.equal(state.boxes.map(b => b.key).join(''), targets)
  assert.equal(state.error, state.disable ? 'Wasm disabled' : '')
  // The initial hit report precedes busy. Never expose an intermediate
  // idle frame that could accept input against a retired program.
  const processing = reports.slice(reports.findIndex(r => r.busy))
  assert.equal(processing.filter(r => !r.busy).length, 1)
  return state
}

try {
  await page.goto(url)
  await page.waitForFunction(() => window.state && !window.state.busy)
  const dashboard = await page.evaluate(() => window.state.boxes.map(b => b.key).join(''))
  assert.equal(dashboard, '8012345679spABCDntwucieadbghjk')
  await page.evaluate(() => {
    window.ui.addEventListener('message', ({ data }) => {
      if ('busy' in data) {
        const { tape, focus, busy, error, display, disable, boxes } = data
        window.reports.push({ tape, focus, busy, error, display, disable, keys: boxes.map(b => b.key).join('') })
      }
    })
  })
  const loaded = requests.length
  await page.context().setOffline(true)

  const reset = await check('reset', click('w'), () => key('r'), ['w', ''], dashboard)
  assert.match(reset.boxes.find(b => b.key === 'n').label, /selected/)
  await check('paste', click('t'), paste, ['t', ''], 'XY')
  assert.ok(cases.paste.inputs[1].pair)
  await check('example', click('X'), () => key('e'), ['X', ''], dashboard)
  const restored = await check('restore', click('w'), () => key('z'), ['w', 'w'], dashboard)
  assert.match(restored.boxes.find(b => b.key === 'w').label, /selected/)

  await idleCommand(page, 'example')
  const off = await check('display', click('w'), () => key('f'), ['w'], '')
  assert.ok(!off.display && !off.disable)
  await key('f')
  await page.waitForFunction(() => window.state.display)
  assert.deepEqual(await page.evaluate(() => window.state.boxes), restored.boxes)
  await idleCommand(page, 'example')
  const disabled = await check('wasm', click('t'), () => key('w'), ['t', 't'], '')
  assert.ok(disabled.display && disabled.disable)
  await key('w')
  await page.waitForFunction(() => !window.state.disable && !window.state.busy)
  assert.match(await page.evaluate(() => window.state.boxes.find(b => b.key === 't').label), /selected/)
  // The disabled shape fails by design. A second W during that request
  // must still restore the first call's input with the table enabled.
  await check('wasm-roundtrip', () => key('w'), () => key('w'), ['t', 't'], dashboard)
  assert.deepEqual(cases['wasm-roundtrip'].inputs.map(i => i.disable), [true, false])

  // A click before the paste belongs to the old program. A click at its
  // former position and Enter after the paste must not cross the boundary.
  await idleCommand(page, 'example')
  await check('mixed', click('t'), async () => {
    await action(page, 'A')
    await paste()
    await page.mouse.click(300, 120)
    await key('Enter')
    await key('r')
  }, ['t', 'tA', '', ''], 'XY')
  assert.deepEqual(cases.mixed.inputs.map(i => i.pair), [false, false, true, true])

  // X commits, Y fails, the queued second X must be discarded. Z still
  // restores the last successful X even though it arrived during that run.
  await idleCommand(page, 'apply', pair.replace('b = b + 1', 'error("stop")'))
  const recovered = await check('recover', click('X'), async () => {
    await action(page, 'Y')
    await action(page, 'X')
    await key('z')
  }, ['X', 'XY', 'X'], 'XY')
  assert.deepEqual(recovered.boxes.map(b => b.label), ['Count 2', 'Count 3'])
  assert.equal(requests.length, loaded)
  assert.deepEqual(errors, [])
} finally {
  server?.kill()
  await browser.close()
}
