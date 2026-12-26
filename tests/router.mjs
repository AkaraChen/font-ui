import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { action, availableHeight, command, compare, focus, launch, settle, suite } from './shaper-driver.mjs'

const out = 'test-results/shaper/router/'
mkdirSync(out, { recursive: true })
const dashboard = readFileSync('shaper/browser/site/dashboard.lua', 'utf8')
const example = readFileSync('tests/router.lua', 'utf8')
const names = ['Dashboard', 'Lifecycle', 'Analytics', 'Projects', 'Team', 'Data Library',
  'Reports', 'More', 'Acme Inc.', 'shadcn']
const { server, page, browser, url, requests, errors } = await launch({ width: 1440, height: 820 }, { hasTouch: true })
let tape = '', source = dashboard, checked = 0, touch = false
const cases = []

// Read actual title, body and highlight ink from independent HarfBuzz.
function inspect(call) {
  const { native } = compare(call)
  let title = '', body = ''
  const tint = new Set(), baselines = new Set()
  for (const line of native.stdout.trim().split('\n')) {
    const [glyph, , cluster, , , y] = line.split(' ')
    if (glyph.startsWith('ui.tint.')) tint.add(String.fromCharCode(+cluster))
    const letter = glyph.match(/^ui\.(title|brand|large|body|medium|muted|small|badge|inverse)\.([\dA-F]{2})$/)
    if (!letter) continue
    const ch = String.fromCharCode(parseInt(letter[2], 16))
    if (letter[1] === 'title' && cluster === '0') {
      title += ch
      baselines.add(y)
    } else body += ch
  }
  assert.equal(baselines.size, 1, title)
  return { title, body, tint }
}

async function check(name, title, content) {
  const { width } = page.viewportSize()
  const state = await settle(page, source + `--@${width}x${await availableHeight(page)}:${tape}`)
  assert.equal(state.error, '')
  assert.equal(state.tape, tape)
  const { calls, hits, scrollWidth, scroll } = await page.evaluate(i => ({
    calls: window.calls.slice(i), hits: window.hits.splice(0), scrollWidth: document.documentElement.scrollWidth,
    scroll: scrollY
  }), checked)
  checked += calls.length
  assert.equal(scrollWidth, width)
  const ink = calls.map(inspect).at(-1)
  assert.equal(ink.title, title)
  assert.ok(ink.body.includes(content), name + ' ' + ink.body)
  const boxes = state.boxes
  const byKey = Object.fromEntries(boxes.map(b => [b.key, b]))
  assert.equal(Object.keys(byKey).length, boxes.length)
  for (const [i, b] of boxes.entries()) {
    assert.ok(b.x >= 0 && b.x + b.width <= width && b.label)
    for (const c of boxes.slice(i + 1)) {
      assert.ok(b.x + b.width <= c.x || c.x + c.width <= b.x ||
        b.y + b.height <= c.y || c.y + c.height <= b.y, b.label + ' overlaps ' + c.label)
    }
  }
  if (source === dashboard && byKey[0]) {
    const current = names.indexOf(title)
    assert.deepEqual(boxes.filter(b => b.label.endsWith(', current')).map(b => b.key), [String(current)])
    for (const [i, label] of names.entries()) {
      assert.equal(byKey[i].label, label + (i === current ? ', current' : ''))
      // The profile avatar has its own tint even on other pages.
      if (i !== 9) assert.equal(ink.tint.has(String(i)), i === current)
    }
  }
  const inputs = calls.map(c => c.input.split('--@').at(-1))
  const shot = name + '.png'
  await page.screenshot({ path: out + shot })
  cases.push({ name, width, inputs, hits, scroll, focus: state.focus, boxes, title, body: ink.body, shot })
  console.log(name, title, inputs)
  return byKey
}

async function press(key, name, title, text, keyboard) {
  if (keyboard) {
    await focus(page, key)
    await page.keyboard.press(keyboard)
  } else await action(page, key, touch)
  tape += key
  return check(name, title, text)
}

function preserved(boxes) {
  assert.match(boxes.w.label, /selected, Dec 25 - Dec 31/)
  assert.equal(boxes.u.label, 'All documents, 2 of 10 selected, mixed')
  assert.equal(boxes.c.label, 'Cover page, checked')
  assert.equal(boxes.i.label, 'Table of contents, checked')
}

async function roundtrip(prefix) {
  await press('w', prefix + '-week', 'Dashboard', 'Dec 25 - Dec 31')
  await press('c', prefix + '-one', 'Dashboard', '1 of 10 selected')
  const before = await press('i', prefix + '-two', 'Dashboard', '2 of 10 selected')
  preserved(before)
  const analytics = await press('2', prefix + '-analytics', 'Analytics', 'Daily average')
  assert.match(analytics.w.label, /selected, Dec 25 - Dec 31/)
  assert.ok(!analytics.c && !analytics.A && !analytics.p)
  // Hit blank space near the old card's top edge. Enter cannot reactivate it.
  const n = await page.evaluate(() => window.responses)
  await page.mouse.click(before.A.x + before.A.width / 2, before.A.y + 12)
  await page.keyboard.press('Enter')
  await page.waitForFunction(n => window.responses > n, n)
  assert.deepEqual(await page.evaluate(() => [window.hits, window.state.focus]), [[], undefined])
  if (touch) {
    // At 320 the centre of the old card now belongs to the 30-day choice.
    await page.touchscreen.tap(before.A.x + before.A.width / 2, before.A.y + before.A.height / 2)
    tape += 't'
    await check('phone-retarget', 'Analytics', 'Dec 2 - Dec 31')
    assert.deepEqual(cases.at(-1).hits.map(h => h.row), ['t'])
    await press('w', 'phone-week-again', 'Analytics', 'Dec 25 - Dec 31')
  }
  await press('2', prefix + '-repeat', 'Analytics', 'Mobile share')
  await press('4', prefix + '-team', 'Team', 'Eddie Lake')
  await press('I', prefix + '-member', 'Team', 'Executive summary')
  await press('r', prefix + '-back', 'Analytics', 'Dec 25 - Dec 31')
  const restored = await press('r', prefix + '-restored', 'Dashboard', '2 of 10 selected')
  assert.ok(!restored.r)
  preserved(restored)
}

try {
  const response = page.waitForResponse(url + 'experiment.ttf')
  await page.goto(url)
  const font = await (await response).body()
  assert.ok(font.equals(readFileSync(suite + 'experiment.ttf')))
  await check('desktop', 'Dashboard', 'Total Visitors')
  const loaded = requests.length
  await page.context().setOffline(true)
  assert.ok(!(await press('0', 'root', 'Dashboard', 'Total Revenue')).r)
  await roundtrip('desktop')
  await press('1', 'lifecycle', 'Lifecycle', 'Documents by status')
  await press('F', 'completed', 'Lifecycle', 'Executive summary')
  await press('3', 'projects', 'Projects', '4 of 10 complete')
  await press('x', 'unfinished', 'Projects', 'Show all')
  assert.ok(!cases.at(-1).body.includes('Table of contents'))
  await press('5', 'library', 'Data Library', '2 of 10 selected')
  await press('e', 'third', 'Data Library', '3 of 10 selected')
  await press('6', 'reports', 'Reports', '2 / 3Total target38Total limit51')
  await press('o', 'edit', 'Data Library', '3 of 10 selected')
  await press('e', 'remove', 'Data Library', '2 of 10 selected')
  await press('r', 'updated', 'Reports', '1 / 2Total target20Total limit27')
  await press('7', 'more', 'More', 'Quick links')
  await press('r', 'close', 'Reports', 'Selected documents')
  await press('7', 'reopen', 'More', 'Quick links')
  await press('q', 'shortcut', 'Analytics', 'Dec 25 - Dec 31')
  await press('t', 'month', 'Analytics', 'Dec 2 - Dec 31')
  await press('8', 'workspace', 'Acme Inc.', 'Monthly performance')
  await press('p', 'period', 'Acme Inc.', '$1,111.11')
  await press('f', 'reviewers', 'Team', 'Executive summary')
  await press('9', 'profile', 'shadcn', 'My selection (2)')
  await press('o', 'choose', 'Data Library', '2 of 10 selected')
  await press('0', 'home', 'Dashboard', '$1,111.11')
  await press('s', 'fold', 'Dashboard', 'Dec 2 - Dec 31')
  await press('2', 'key-analytics', 'Analytics', 'Daily average', 'Space')
  await press('r', 'key-back', 'Dashboard', '2 of 10 selected', 'Enter')

  // Hold a real response. Resolve all clicks in the old layout, then
  // resize before commit. The retired A must not come back with page 0.
  await page.keyboard.press('r')
  tape = ''
  await check('reset', 'Dashboard', '0 of 10 selected')
  await command(page, 'hold')
  await action(page, '2')
  await page.waitForFunction(() => window.release)
  for (const key of '30A') await action(page, key)
  await page.setViewportSize({ width: 1280, height: 820 })
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  await command(page, 'hold')
  await page.evaluate(() => window.release())
  await page.waitForFunction(() => window.release)
  // The new page is known but its resized frame has not arrived yet.
  await page.mouse.click(410, 170)
  await command(page, 'barrier')
  await page.waitForFunction(() => window.drained)
  assert.ok(!await page.evaluate(() => window.state.boxes.some(b => b.key === 'A')))
  await page.evaluate(() => window.release())
  tape = '230'
  await check('burst', 'Dashboard', '$1,250.00')
  assert.equal(cases.at(-1).hits.map(h => h.row).join(''), '230A')
  await press('r', 'ordered', 'Projects', 'Hide completed')
  await command(page, 'hold')
  await action(page, '2')
  await page.waitForFunction(() => window.release)
  await page.keyboard.press('r')
  await page.waitForFunction(() => !window.state.boxes.length)
  await page.evaluate(() => window.release())
  tape = ''
  assert.ok(!(await check('clear', 'Dashboard', '0 of 10 selected')).r)

  await page.setViewportSize({ width: 320, height: 844 })
  touch = true
  const hidden = await check('phone', 'Dashboard', 'Total Visitors')
  assert.ok(!hidden[0])
  await press('m', 'rail', 'Dashboard', 'Total Visitors')
  await roundtrip('phone')
  await press('7', 'phone-more', 'More', 'Quick links')
  await press('y', 'phone-report', 'Reports', 'Selected documents')
  await press('m', 'phone-collapse', 'Reports', 'Selected documents')
  await press('r', 'phone-close', 'More', 'Quick links')
  await press('r', 'phone-home', 'Dashboard', '2 of 10 selected')

  // Paste a second app while a transition is being shaped.
  await press('m', 'reopen-rail', 'Dashboard', 'Total Visitors')
  await command(page, 'hold')
  await action(page, '2', true)
  await page.waitForFunction(() => window.release)
  source = example
  tape = ''
  await page.evaluate(text => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', text)
    window.dispatchEvent(new ClipboardEvent('paste', { clipboardData }))
  }, example)
  await page.waitForFunction(() => !window.state.boxes.length)
  await page.evaluate(() => window.release())
  await check('pasted', 'Home', 'Open guide')
  await press('Y', 'bottom', 'Home', 'Open guide')
  await press('X', 'guide', 'Guide', 'Use Tab')
  await press('Y', 'guide-back', 'Home', 'Open guide')
  await page.keyboard.press('e')
  source = dashboard
  tape = ''
  assert.ok(!(await check('example', 'Dashboard', '0 of 10 selected')).r)
  // Register one extra page and one new menu item entirely in Lua.
  source = dashboard
    .replace('Dashboard = Dashboard,', 'Guide = function() return Text("Keyboard shortcuts", "brand") end, Dashboard = Dashboard,')
    .replace('local links = {}', 'shortcuts.Guide = navigate("v", "Guide")\nlocal links = {}')
    .replace('Text("Quick links", "brand"),', 'Text("Quick links", "brand"), Shortcut("Guide", "file", "Open guide"),')
  await command(page, 'apply', source)
  await check('extended', 'Dashboard', 'Total Visitors')
  await press('m', 'extended-rail', 'Dashboard', 'Total Visitors')
  await press('7', 'extended-menu', 'More', 'Open guide')
  await press('v', 'extra-page', 'Guide', 'Keyboard shortcuts')
  await press('r', 'extra-back', 'More', 'Open guide')
  assert.equal(requests.filter(([, path]) => path === 'experiment.ttf').length, 1)
  assert.equal(page.url(), url)
  assert.equal(requests.length, loaded)
  assert.deepEqual(errors, [])
  writeFileSync(out + 'summary.json', JSON.stringify({ browser: browser.version(), requests,
    sha256: createHash('sha256').update(font).digest('hex'), checked, cases }, null, 2))
} finally {
  server?.kill()
  await browser.close()
}
