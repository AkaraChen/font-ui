import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'
import { action, availableHeight, command, compare, focus, launch, settle, suite } from './shaper-driver.mjs'

const out = 'test-results/shaper/documents/'
mkdirSync(out, { recursive: true })
const source = readFileSync('shaper/browser/site/dashboard.lua', 'utf8')
const { server, page, browser, url, errors, requests } = await launch({ width: 1440, height: 820 }, { hasTouch: true })
const cases = []
let checked = 0

// Read the visible text and the three square variants from independent
// HarfBuzz output. Ignore all the zero-ink strings used for hit labels.
function inspect(output, boxes) {
  let text = ''
  const marks = {}
  for (const line of output.trim().split('\n')) {
    const [glyph, , cluster] = line.split(' ')
    const key = String.fromCharCode(+cluster)
    const letter = glyph.match(/^ui\.(?:brand|medium|body|small|badge|muted)\.([\dA-F]{2})$/)
    if (letter) text += String.fromCharCode(parseInt(letter[1], 16))
    if (glyph === 'ui.accent.r5.0') marks[key] = 'unchecked'
    if (glyph === 'ui.paper.r1.0') marks[key] = 'mixed'
    if (glyph === 'ui.inverse.58') marks[key] = 'checked'
  }
  for (const b of boxes) assert.equal(marks[b.key], b.label.split(', ').at(-1))
  return text.slice(text.lastIndexOf('Documents'))
}

async function check(name, tape, selected, { code = source, ids = 'cieadbghjk', days = 90 } = {}) {
  const { width, height } = page.viewportSize()
  const state = await settle(page, code + `--@${width}x${await availableHeight(page)}:${tape}`)
  assert.equal(state.error, '')
  assert.equal(state.tape, tape)
  const { calls, hits, scrollWidth } = await page.evaluate(start => ({
    calls: window.calls.slice(start), hits: window.hits.splice(0), scrollWidth: document.documentElement.scrollWidth
  }), checked)
  checked += calls.length
  assert.equal(scrollWidth, width)
  const active = state.boxes.filter(b => 'ntw'.includes(b.key) && b.label.includes('selected'))
  assert.equal(active.length, 1)
  assert.ok(active[0].label.startsWith('Last ' + days + ' days,'))
  const boxes = state.boxes.slice(state.boxes.findIndex(b => b.key === 'w') + 1)
  const native = calls.map(call => compare(call).native).at(-1)
  const text = inspect(native.stdout, boxes)
  const n = selected.length
  const summary = n + ' of ' + ids.length + ' selected'
  assert.ok(text.startsWith('Documents' + summary), text)
  if (ids) {
    const mode = !n ? 'unchecked' : n === ids.length ? 'checked' : 'mixed'
    assert.equal(boxes.map(b => b.key).join(''), 'u' + ids)
    assert.equal(boxes[0].label, 'All documents, ' + summary + ', ' + mode)
    for (const [i, b] of boxes.slice(1).entries()) {
      assert.equal(b.label.endsWith(', checked'), selected.includes(b.key))
      assert.ok(b.x === boxes[0].x && b.width === 44 && b.height === 44)
      assert.ok(b.y > boxes[i].y + boxes[i].height)
    }
  } else {
    assert.equal(boxes.length, 0)
    assert.ok(text.endsWith('No documents'))
  }
  const { glyphs, metrics, ms } = calls.at(-1)
  const [marker, , , right, bottom] = glyphs[0]
  for (const [gid, , , x, y] of glyphs) {
    if (gid === marker) continue
    const [, bx, by, w, h] = metrics[gid]
    assert.ok(x + bx >= 0 && x + bx + w <= right && y + by <= 0 && y + by + h >= bottom)
  }
  const inputs = calls.map(c => c.input.split('--@').at(-1))
  const item = { name, width, height, tape, inputs, hits, boxes, text, focus: state.focus, ms }
  cases.push(item)
  console.log(name, width, tape, summary, ms)
  // Full-page captures can briefly resize a scrolled Chromium viewport
  // to 1x1, injecting extra frames in the middle of the input sequence.
  if (name !== 'last') {
    await page.evaluate(y => scrollTo(0, (y ?? document.body.scrollHeight) - 100), boxes[0]?.y)
  }
  await page.screenshot({ path: out + name + '.png' })
  return item
}

async function gap(upper, lower) {
  const responses = await page.evaluate(() => window.responses)
  const y = (upper.y + upper.height + lower.y) / 2
  await page.mouse.click(upper.x + 22, y - await page.evaluate(() => scrollY))
  await page.waitForFunction(n => window.responses > n, responses)
  assert.deepEqual(await page.evaluate(() => [window.state.focus, window.hits, window.calls.length]), [undefined, [], checked])
}

const key = k => page.keyboard.press(k)
try {
  const response = page.waitForResponse(url + 'experiment.ttf')
  await page.goto(url)
  const font = await (await response).body()
  assert.ok(font.equals(readFileSync(suite + 'experiment.ttf')))
  const first = await check('initial', '', '')
  assert.ok(first.text.includes('DocumentTypeStatusTargetLimitReviewerCover pageCoverIn progress812Eddie Lake'))
  const loaded = requests.length
  await page.context().setOffline(true)

  // Find the 18px empty outlines in screenshot pixels and resolve their
  // keys only after the actual clicks.
  const { width, height, data } = PNG.sync.read(await page.screenshot())
  const points = []
  const accent = i => data[i] === 172 && data[i + 1] === 172 && data[i + 2] === 176
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width - 18; x++) {
      const i = 4 * (y * width + x)
      if (accent(i) && accent(i + 17 * 4) && !accent(i + 8 * 4)) {
        points.push({ x: x + 9, y: y + 4 })
        y += 18
        break
      }
    }
  }
  assert.equal(points.length, 11)
  const click = i => page.mouse.click(points[i].x, points[i].y)
  await click(1)
  const one = await check('one', 'c', 'c')
  assert.equal(one.hits[0].row, 'c')
  await gap(one.boxes[1], one.boxes[2])
  await click(2)
  await check('mixed', 'ci', 'ci')
  await click(0)
  await check('all', 'ciu', 'cieadbghjk')
  await click(0)
  await check('clear', 'ciuu', '')

  await focus(page, 'c')
  await key('Space')
  assert.equal((await check('keyboard', 'ciuuc', 'c')).focus, 'c')
  await key('Tab')
  await key('Enter')
  assert.equal((await check('second', 'ciuuci', 'ci')).focus, 'i')
  await key('Shift+Tab')
  await key('Shift+Tab')
  await key('Space')
  await check('key-all', 'ciuuciu', 'cieadbghjk')
  await key('Enter')
  await check('key-clear', 'ciuuciuu', '')
  await key('Escape')
  await page.waitForFunction(() => !window.state.focus)

  await command(page, 'hold')
  await action(page, 'h')
  await page.waitForFunction(() => window.release)
  for (const id of 'cchd') await action(page, id)
  await page.evaluate(() => window.release())
  let tape = 'ciuuciuuhcchd'
  const rapid = await check('rapid', tape, 'd')
  assert.equal(rapid.hits.map(h => h.row).join(''), 'hcchd')
  assert.deepEqual(rapid.inputs.map(s => s.split(':')[1]), [4, 3, 2, 1, 0].map(n => tape.slice(0, tape.length - n)))
  await action(page, 'w')
  const week = { days: 7 }
  await check('week', tape += 'w', 'd', week)
  for (const width of [1440, 1280, 390, 320]) {
    const toggle = width >= 720 ? 's' : 'm'
    if (width !== 1440) {
      await page.setViewportSize({ width, height: width >= 720 ? 820 : 844 })
      await check('resize-' + width, tape, 'd', week)
    }
    await action(page, toggle)
    await check('toggle-' + width, tape += toggle, 'd', week)
    await action(page, toggle)
    await check('back-' + width, tape += toggle, 'd', week)
  }

  await action(page, 'd', true)
  await check('tap-reset', tape += 'd', '', week)
  for (const [id, selected] of [['c', 'c'], ['i', 'ci'], ['u', 'cieadbghjk'], ['u', '']]) {
    await action(page, id, true)
    await check('tap-' + tape.length, tape += id, selected, week)
  }
  await focus(page, 'k')
  const visible = await page.evaluate(() => {
    const last = window.state.boxes.at(-1)
    return last.y >= scrollY && last.y + last.height <= scrollY + innerHeight
  })
  assert.ok(visible)
  await key('Space')
  await check('last', tape += 'k', 'k', week)

  // Change only the records. Duplicate titles must still toggle independently.
  const replace = lua => source.replace('local documentTable, selection =', lua + '\nlocal documentTable, selection =')
  const code = replace(`
documents = { documents[8], documents[1], documents[4] }
documents[1].title = "Scope and implementation requirements for the new reporting system"
documents[2].title = documents[1].title
documents[3].id = "v"`)
  const changed = { code, ids: 'hcv' }
  await command(page, 'apply', code)
  const edited = await check('edited', '', '', changed)
  assert.ok(edited.text.replaceAll(' ', '').includes('Scopeandimplementationrequirementsforthenewreportingsystem'))
  assert.equal(edited.boxes[1].label, edited.boxes[2].label)
  await action(page, 'c', true)
  await check('duplicate', 'c', 'c', changed)
  await action(page, 'v', true)
  await check('new-id', 'cv', 'cv', changed)
  await action(page, 'u', true)
  await check('edited-all', 'cvu', 'hcv', changed)
  const empty = replace('documents = {}')
  await command(page, 'apply', empty)
  await check('empty', '', '', { code: empty, ids: '' })
  assert.equal(requests.length, loaded)
  assert.deepEqual(errors, [])
  writeFileSync(out + 'summary.json', JSON.stringify({ browser: browser.version(), checked, points, cases }, null, 2))
} finally {
  await browser.close()
  server?.kill()
}
