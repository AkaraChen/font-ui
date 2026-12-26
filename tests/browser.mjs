import { checkInput } from './input.mjs'
import { chromium } from 'playwright'
import { spawn, execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { mkdirSync, writeFileSync, readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { PNG } from 'pngjs'

const dir = 'test-results/'
mkdirSync(dir, { recursive: true })
const browser = await chromium.launch()
const server = spawn('python3', [
  '-u',
  '-m',
  'http.server',
  '0',
  '--bind',
  '127.0.0.1',
  '--directory',
  'web',
])
const [ready] = await once(server.stdout, 'data')
const url = 'http://127.0.0.1:' + String(ready).match(/port (\d+)/)[1]
const errors = []
const page = await browser.newPage({ viewport: { width: 1280, height: 960 }, hasTouch: true })
page.on('pageerror', (e) => errors.push(e.message))
const ui = page.locator('font-ui')
const dsl = () => ui.evaluate((f) => f.dsl)
const snap = (name) => page.screenshot({ path: dir + name + '.png', fullPage: true })
const focus = () => page.evaluate(() => document.activeElement?.dataset.id)
const key = (k) => page.keyboard.press(k)
const hit = async (id, ratio = 0.5, touch = false) => {
  const { x, y } = await page.evaluate(
    async ({ id, ratio }) => {
      const f = document.querySelector('font-ui')
      const { fields } = (await import('./codec.js')).compile(f.dsl)
      const field = fields.find((n) => n.id === id)
      const n = f.querySelector('.portable').firstChild,
        r = new Range()
      r.setStart(n, field.start)
      r.setEnd(n, field.end)
      const box = r.getBoundingClientRect()
      return { x: box.left + box.width * ratio, y: box.top + box.height / 2 }
    },
    { id, ratio },
  )
  if (touch) await page.touchscreen.tap(x, y)
  else await page.mouse.click(x, y)
}
const compile = (source) =>
  page.evaluate(async (source) => {
    const { text, fields, pad } = (await import('./codec.js')).compile(source)
    return {
      text,
      pad,
      fields: fields.map(({ id, from, start, end }) => ({ id, from, start, end })),
    }
  }, source)
const swift = (source, ...args) =>
  JSON.parse(execFileSync(dir + 'profile', ['--dump', ...args], { input: source }))
const compare = async (source, name, args = []) => {
  const result = await compile(source)
  if (name) writeFileSync(dir + name + '.json', JSON.stringify(result, null, 2))
  if (process.env.SWIFT) assert.deepEqual(result, swift(args.length ? sample : source, ...args))
}
const sample = readFileSync('web/profile.ui', 'utf8').trim()
const mode = (name) => page.locator('[data-mode=' + name + ']').click()
const shot = async (name) =>
  PNG.sync.read(await page.locator('#view').screenshot({ path: dir + name + '.png' }))
const blue = (png) => {
  let count = 0
  for (let i = 0; i < png.data.length; i += 4)
    if (png.data[i] < 60 && png.data[i + 2] > 210) count++
  return count
}
try {
  console.log('Chromium', browser.version())
  await page.goto(url)
  await ui.waitFor()
  await page.evaluate(() => document.fonts.ready)
  assert.equal(await dsl(), sample)
  await compare(sample, 'initial')
  await snap('demo')
  const live = await shot('live')
  await mode('plain')
  assert.equal(await page.locator('#view *').count(), 1)
  const plain = await shot('plain')
  await mode('off')
  const off = await shot('off')
  console.log(
    'mode sizes',
    live.width,
    live.height,
    plain.width,
    plain.height,
    'blue pixels',
    ...[live, plain, off].map(blue),
  )
  assert.ok(live.data.equals(plain.data), 'live and plain pixels must match')
  assert.ok(blue(live) > 4000 && blue(off) === 0)
  await mode('live')
  await hit('news')
  await compare(await dsl(), 'news', ['news'])
  await hit('team')
  await compare(await dsl(), 'team', ['news', 'team'])
  assert.equal(await focus(), 'team')
  await key('ArrowLeft')
  assert.equal(await focus(), 'personal')
  await key('Tab')
  await key('Space')
  assert.equal(await focus(), 'news')
  assert.equal(
    await page.getByRole('checkbox', { name: 'Send me product updates' }).isChecked(),
    true,
  )
  await key('Tab')
  assert.equal(await focus(), 'save')
  await key('Enter')
  assert.equal(await focus(), 'email')
  assert.match(await dsl(), /error="Enter a valid email address"/)
  assert.equal(
    await page.getByRole('textbox', { name: 'Email address' }).getAttribute('aria-invalid'),
    'true',
  )
  await snap('error')
  await compare(await dsl(), 'error')
  await page.keyboard.type('ada@font.test')
  assert.equal(await focus(), 'email')
  await key('Enter')
  assert.match(await page.locator('#message').textContent(), /已提交/)
  await hit('save')
  assert.match(await page.locator('#message').textContent(), /已提交/)
  await snap('submitted')
  await hit('name', 0.15)
  assert.equal(await focus(), 'name')
  assert.match(await dsl(), /selection="2:2"/)
  await key('ControlOrMeta+a')
  await page.waitForFunction(() =>
    document.querySelector('font-ui').dsl.includes('selection="0:8"'),
  )
  await snap('selected')
  await compare(await dsl(), 'selection')
  await page.keyboard.type('A&B <C>')
  assert.match(await dsl(), /A&amp;B &lt;C/)
  await key('ControlOrMeta+a')
  const session = await page.context().newCDPSession(page)
  await session.send('Input.imeSetComposition', { text: 'ni', selectionStart: 2, selectionEnd: 2 })
  await session.send('Input.insertText', { text: '你好' })
  await page.keyboard.type(' Ada')
  assert.match(await dsl(), /value="你好 Ada"/)
  await snap('ime')
  await compare(await dsl(), 'han')
  await key('ControlOrMeta+a')
  await page.keyboard.insertText('Long text with a tail and 🐈')
  await compare(await dsl(), 'long')
  assert.equal(await focus(), 'name')
  await key('Tab')
  assert.equal(await focus(), 'email')
  await key('Shift+Tab')
  assert.equal(await focus(), 'name')
  await page.locator('#reset').click()
  assert.equal(await dsl(), sample)

  // A non-sample string and slot count exercise actual shaping and both DSL parsers.
  for (const [text, cols, pad] of [
    ['OK', 18, 0],
    ['Create workspace', 32, 100],
  ]) {
    const changed = sample.replace('Save changes', text).replace('24', cols).replace('20', pad)
    await ui.evaluate((el, v) => (el.dsl = v), changed)
    await compare(changed)
    await hit('save', 0.9)
    assert.equal(await focus(), 'email')
    await page.locator('#reset').click()
  }
  await checkInput(page, hit, compare)
  await page.setViewportSize({ width: 320, height: 900 })
  assert.ok(
    await page.evaluate(
      () =>
        document.documentElement.scrollWidth <= 320 &&
        document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth,
    ),
  )
  await snap('narrow')
  await hit('name', 0.3, true)
  assert.equal(await focus(), 'name')
  await hit('team', 0.5, true)
  assert.equal(await focus(), 'team')
  await page.locator('#size').selectOption({ label: '24' })
  await page.locator('#cols').selectOption({ label: '32' })
  await page.locator('#pad').selectOption({ label: '100' })
  assert.ok(
    await page.evaluate(
      () =>
        document.documentElement.scrollWidth <= 320 &&
        document.querySelector('#view').scrollWidth > document.querySelector('#view').clientWidth,
    ),
  )
  const top = await page.locator('#view').evaluate((el) => el.getBoundingClientRect().top)
  const beforeScroll = await dsl()
  const touch = (type, x) =>
    session.send('Input.dispatchTouchEvent', {
      type,
      touchPoints: x === null ? [] : [{ x, y: Math.round(top + 5.5 * 24 * 3.25) }],
    })
  await touch('touchStart', 215)
  await touch('touchMove', 150)
  await touch('touchMove', 85)
  await touch('touchEnd', null)
  await page.waitForFunction(() => document.querySelector('#view').scrollLeft > 0, null, {
    timeout: 2000,
  })
  assert.equal(await dsl(), beforeScroll)
  await page.setViewportSize({ width: 1440, height: 1300 })
  await page.evaluate(() => (document.body.style.zoom = '1.5'))
  await hit('news')
  assert.equal(await focus(), 'news')
  assert.ok(
    await page.evaluate(
      () =>
        document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth,
    ),
  )
  await snap('zoom')
  await compare(await dsl(), 'zoom')
  assert.deepEqual(errors, [])
  console.log(
    'PASS modes, hit, selection, IME, validation, submit, keyboard, 320px and zoom',
    process.env.SWIFT ? 'with Swift parity' : '(Swift comparison disabled)',
  )
} finally {
  server.kill()
  await browser.close()
}
