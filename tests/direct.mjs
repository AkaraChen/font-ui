import assert from 'node:assert/strict'
import { once } from 'node:events'
import { spawn, execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'

const out = 'test-results/'
const map = JSON.parse(readFileSync(out + 'literal.json'))
const server = process.env.PREVIEW
  ? null
  : spawn('python3', ['-u', '-m', 'http.server', '0', '--bind', '127.0.0.1', '--directory', 'web'])
const base =
  process.env.PREVIEW ||
  'http://127.0.0.1:' + String((await once(server.stdout, 'data'))[0]).match(/port (\d+)/)[1] + '/'
const browser = await chromium.launch()
const viewport = { width: 1250, height: 1000 }
const page = await browser.newPage({ viewport })
const ref = await browser.newPage({ viewport })
const plain = await browser.newPage({ javaScriptEnabled: false, viewport })
const requests = [],
  errors = [],
  cases = [],
  hits = []
page.on('request', (r) => requests.push(r.url().slice(base.length)))
page.on('pageerror', (e) => errors.push(e.message))
const stack = page.locator('#stack')
const input = readFileSync('web/direct.lua', 'utf8')
let source = input
const key = (k) => page.keyboard.press(k)

// Take input coordinates from blue runs in the rendered image, independently
// of the dimensions, even the number, of transparent DOM buttons.
async function ink() {
  const box = await stack.boundingBox()
  const image = PNG.sync.read(await stack.screenshot())
  const rows = []
  for (let y = 0; y < image.height; y++) {
    let count = 0
    for (let x = 0; x < image.width; x++) {
      const o = 4 * (image.width * y + x)
      if (image.data[o] < 80 && image.data[o + 2] > 155) count++
    }
    if (count < image.width / 2) continue
    const py = Math.floor(box.y) + y
    if (!rows.length || rows.at(-1).bottom < py - 1) rows.push({ top: py })
    rows.at(-1).bottom = py
  }
  return { x: Math.floor(box.x + image.width * 0.23), rows }
}
async function point(i, gap = false, hold = false) {
  const { x, rows } = await ink()
  const y = Math.round(
    gap
      ? (rows[i].bottom + rows[i + 1].top) / 2
      : rows[i].top + (rows[i].bottom - rows[i].top) * 0.7,
  )
  const before = await page.textContent('#events')
  if (hold) {
    await page.mouse.move(x, y)
    await page.mouse.down()
  } else await page.mouse.click(x, y)
  const after = await page.textContent('#events')
  hits.push({ x, y, rows, gap, hold, before, after })
  if (gap) assert.equal(after, before)
}
async function run(draft, valid = true) {
  await page.fill('#code', draft)
  await page.click('#run')
  assert.match(await page.textContent('#message'), valid ? /已排印/ : /保留上次/)
  if (valid) source = draft
}
async function check(name, events, focus, down = false) {
  const text = await page.textContent('#wire')
  const enabled = await page.isChecked('#replay')
  assert.equal(text, source + '--' + events)
  assert.equal(await page.textContent('#source'), text)
  assert.equal(await page.textContent('#events'), [...events].join(' → '))
  const labels = execFileSync(
    'dist/complete/src/lua',
    ['tests/oracle.lua', enabled ? events : ''],
    { input: text, encoding: 'utf8' },
  )
    .trimEnd()
    .split('\n')
  // Only the separate reference page receives expected labels. Its copy
  // of the font has no GSUB and directly maps the final glyphs to PUA.
  const glyphs = []
  for (const [i, label] of labels.entries()) {
    const prefix = ('ABC'[i] === focus ? (down ? 'down' : 'focus') : 'line') + i + '.'
    const left = Math.floor((15 - label.length) / 2)
    const letters = [...label].map((c) =>
      c === ' ' ? '2500' : c.charCodeAt(0).toString(16).padStart(4, '0').toUpperCase(),
    )
    for (const g of [
      'begin',
      ...Array(left).fill('pad'),
      ...letters,
      ...Array(15 - label.length - left).fill('pad'),
      'end',
    ]) {
      assert.ok(map[prefix + g], prefix + g)
      glyphs.push(map[prefix + g])
    }
  }
  const styles = await stack.getAttribute('style')
  await ref.evaluate(
    ({ styles, glyphs }) => {
      document.querySelector('#stack').setAttribute('style', styles)
      const span = document.querySelector('#wire')
      span.style.fontFamily = 'Literal'
      span.textContent = String.fromCodePoint(...glyphs)
    },
    { styles, glyphs },
  )
  const actual = await stack.screenshot({ path: out + 'direct-' + name + '.png' })
  const expected = await ref.locator('#stack').screenshot()
  if (!PNG.sync.read(actual).data.equals(PNG.sync.read(expected).data)) {
    writeFileSync(out + 'mismatch.png', expected)
    throw Error(name + ' differs from ' + labels.join(', '))
  }
  cases.push({ name, source, text, events, enabled, labels, focus, down })
  console.log(name, events, labels, 'pixel match')
}
try {
  console.log(browser.version())
  await plain.goto(base + 'plain-lua.html')
  await plain.screenshot({ path: out + 'direct-plain.png', fullPage: true })
  for (const p of [page, ref]) {
    await p.goto(base + 'lua.html')
    await p.waitForSelector('#hits button', { timeout: 4000 })
  }
  await ref.evaluate(
    async (src) => {
      document.fonts.add(
        await new FontFace('Literal', 'url(data:font/ttf;base64,' + src + ')').load(),
      )
    },
    readFileSync(out + 'literal.ttf').toString('base64'),
  )
  await check('initial', '')
  await point(0)
  await check('a', 'A', 'A')
  await point(1)
  await check('ab', 'AB', 'B')
  await point(0)
  await check('aba', 'ABA', 'A')
  await page.screenshot({ path: out + 'direct-page.png', fullPage: true })
  await page.uncheck('#replay')
  await check('disabled', 'ABA')
  await page.check('#replay')
  for (const name of ['label', 'step']) {
    source = readFileSync('web/direct/' + name + '.lua', 'utf8')
    await page.selectOption('#example', 'direct/' + name + '.lua')
    await page.waitForFunction(
      (s) => document.querySelector('#wire').textContent === s + '--',
      source,
    )
    await point(0)
    if (name === 'step') await point(0)
    await check(name, name === 'step' ? 'AA' : 'A', 'A')
  }
  const swapped = input
    .replace('Counter(1), Counter(5)', 'Counter(2), Counter(7)')
    .replace('a(), b()', 'b(), a(), b()')
  assert.equal(swapped, readFileSync('web/direct/share.lua', 'utf8'))
  await run(swapped)
  await point(2, false, true)
  await check('pressed', '', 'C', true)
  await page.mouse.up()
  await check('c', 'C', 'C')
  await point(0)
  await check('ca', 'CA', 'A')
  await point(1)
  await check('cab', 'CAB', 'B')
  await page.screenshot({ path: out + 'direct-cab-page.png', fullPage: true })
  for (const p of [page, ref]) await p.setViewportSize({ width: 390, height: 900 })
  await page.selectOption('#size', '28')
  await point(0, true)
  await point(1, true)
  await check('gap', 'CAB')
  await page.screenshot({ path: out + 'direct-mobile.png', fullPage: true })
  // Start one tab stop before the controls after clicking the empty gap.
  await page.focus('#reset')
  await key('Tab')
  await key('Enter')
  await check('enter', 'CABA', 'A')
  await key('Tab')
  await key('Space')
  await check('space', 'CABAB', 'B')
  for (const p of [page, ref]) await p.setViewportSize(viewport)
  await page.selectOption('#size', '16')
  await point(1, true)
  await point(2)
  await check('resized', 'CABABC', 'C')
  for (const bad of [
    input.replace('+ step', '* step'),
    input.replace('a(), b()', 'a(), z()'),
    input.replace('= 0', '= 100'),
    input + ' '.repeat(512),
    input + ' -- comment',
    'return 1',
    '中文',
  ]) {
    await run(bad, false)
    assert.equal(await page.textContent('#wire'), swapped + '--CABABC')
  }
  await check('rejected', 'CABABC')
  await point(1)
  await check('continued', 'CABABCB', 'B')
  await run(input.replace('= 0', '= 99').replace('Counter(1)', 'Counter(9)'))
  await point(0)
  for (let i = 0; i < 48; i++) await key('Enter')
  await check('cap', 'A'.repeat(48), 'A')
  await page.click('#reset')
  await check('reset', '')
  const times = await page.evaluate(() => {
    const p = document.getElementById('probe')
    const t = document.getElementById('wire').textContent
    return Array.from({ length: 49 }, (_, i) => {
      const start = performance.now()
      p.textContent = t + 'A'.repeat(i)
      p.getBoundingClientRect()
      return performance.now() - start
    })
  })
  console.log(
    'shape & layout ms',
    times.toSorted((a, b) => a - b)[24],
    'p50,',
    Math.max(...times),
    'max',
  )
  console.log('requests', requests)
  assert.deepEqual(errors, [])
  assert.ok(requests.every((path) => !/\.wasm|\.json|core\.js|compiler/.test(path)))
  writeFileSync(out + 'browser-direct.json', JSON.stringify(cases, null, 2))
  writeFileSync(
    out + 'direct-hit.json',
    JSON.stringify({ browser: browser.version(), requests, hits, times }, null, 2),
  )
} finally {
  await browser.close()
  server?.kill()
}
