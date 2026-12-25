import assert from 'node:assert/strict'
import { spawn, spawnSync, execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'
import { layout } from '../web/lua/transport.js'

const out = 'test-results/'
mkdirSync(out, { recursive: true })
const browser = await chromium.launch()
const server = process.env.PREVIEW
  ? null
  : spawn('python3', ['-u', '-m', 'http.server', '0', '--bind', '127.0.0.1', '--directory', 'web'])
const url =
  process.env.PREVIEW ||
  'http://127.0.0.1:' +
    String((await once(server.stdout, 'data'))[0]).match(/port (\d+)/)[1] +
    '/compiled.html'
const size = { width: 1250, height: 940 }
const page = await browser.newPage({ viewport: size })
const reference = await browser.newPage({ viewport: size })
const errors = [],
  cases = []
page.on('pageerror', (err) => errors.push(err.message))
const view = page.locator('#view')
const source = readFileSync('web/lua/components.lua', 'utf8').trim()
const program = JSON.parse(readFileSync('web/lua/program.json', 'utf8'))
const click = async (row) => {
  const box = await page.locator('.portable').evaluate((el, row) => {
    const node = el.firstChild
    const lines = node.data.split('\n')
    const from = lines.slice(0, row).reduce((n, s) => n + s.length + 1, 0)
    const r = new Range()
    r.setStart(node, from)
    r.setEnd(node, from + lines[row].length)
    return r.getBoundingClientRect().toJSON()
  }, row)
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
}
async function run(code, valid = true) {
  await page.fill('#code', code)
  await page.click('#run')
  await page.waitForSelector('#run:enabled')
  const message = await page.textContent('#message')
  assert.match(message, valid ? /已运行/ : /保留上次结果/)
  if (valid) {
    // The browser worker and the production CLI must agree, including edited programs.
    writeFileSync(out + 'edited.lua', code)
    const json = execFileSync('dist/complete/src/lua', [
      'lua/compile.lua',
      out + 'edited.lua',
      'dist/complete/handler.so',
    ])
    assert.deepEqual(await rows(), JSON.parse(json))
  }
}
const rows = async () => (await page.textContent('#program')).split('\n').map((s) => JSON.parse(s))
const key = (k) => page.keyboard.press(k)
async function check(name, events, focus, expected, enabled = true) {
  const data = await page.locator('.portable').evaluate((el) => ({
    text: el.textContent,
    nodes: el.childNodes.length,
    focus: document.activeElement.dataset.id || null,
    size: getComputedStyle(el).fontSize,
  }))
  const compiled = await rows()
  assert.equal(data.nodes, 1)
  assert.equal(data.focus, focus)
  assert.equal(data.text, layout(compiled, [...events], focus).text)
  assert.equal(await page.textContent('#events'), [...events].join(' → ') || '还没有点击')
  const actual = PNG.sync.read(await view.screenshot({ path: out + name + '.png' }))

  // Compare the actual capture with literal labels in a separate page, never
  // writing expected text into the application being tested.
  const literal = expected
    .map((s, i) => {
      const [left, right] = compiled[i].id === focus ? '├┝' : '┚┛'
      return left + s.replaceAll(' ', '─') + right
    })
    .join('\n')
  await reference.setViewportSize(page.viewportSize())
  await reference.locator('font-ui').evaluate(
    (el, { literal, size }) => {
      el.style.fontSize = size
      el.querySelector('.portable').textContent = literal
    },
    { literal, size: data.size },
  )
  const ref = PNG.sync.read(await reference.locator('#view').screenshot())
  assert.ok(actual.data.equals(ref.data), name + ' differs from ' + expected.join(', '))
  cases.push({ name, program: compiled, events: [...events], enabled, expected, ...data })
  console.log(name, events, data.size, focus, expected.join(' / '), 'pixel match')
  return data.text
}
try {
  console.log('Chromium', browser.version())
  for (const p of [page, reference]) {
    await p.goto(url)
    await p.waitForSelector('font-ui button', { state: 'attached' })
    await p.evaluate(() => document.fonts.ready)
  }
  assert.deepEqual(await rows(), program)
  assert.equal(await page.inputValue('#code'), source)
  await check('initial-lua', '', null, ['Count 0', 'Count 0'])
  await click(0)
  await check('a', 'A', 'A', ['Count 1', 'Count 0'])
  await click(1)
  await check('ab', 'AB', 'B', ['Count 1', 'Count 5'])
  await click(0)
  const input = await check('aba', 'ABA', 'A', ['Count 2', 'Count 5'])
  await page.screenshot({ path: out + 'lua-page.png', fullPage: true })
  const toggle = () => page.locator('#replay').evaluate((el) => el.click())
  await toggle()
  assert.equal(await check('disabled', 'ABA', 'A', ['Count 0', 'Count 0'], false), input)
  await toggle()
  await key('Tab')
  await key('Enter')
  await check('enter', 'ABAB', 'B', ['Count 2', 'Count 10'])
  await key('Shift+Tab')
  await key('Space')
  await check('space', 'ABABA', 'A', ['Count 3', 'Count 10'])
  await page.setViewportSize({ width: 390, height: 850 })
  await page.selectOption('#size', '28')
  await click(1)
  await check('reflow', 'ABABAB', 'B', ['Count 3', 'Count 15'])
  await page.screenshot({ path: out + 'lua-mobile.png', fullPage: true })
  await page.setViewportSize(size)
  await page.selectOption('#size', '22')
  await run(source)
  assert.deepEqual(await rows(), program)
  await run(source.replace('Count ', 'Votes ').replace('(1), Counter(5)', '(3), Counter(7)'))
  for (const i of [0, 1, 0]) await click(i)
  await check('edited', 'ABA', 'A', ['Votes 6', 'Votes 7'])
  await page.screenshot({ path: out + 'lua-edited.png', fullPage: true })
  await run(source.replace('count + step', 'count * step'), false)
  await run(`error('[{}]', 0)`, false)
  await check('rejected', 'ABA', null, ['Votes 6', 'Votes 7'])
  const fixtures = out + 'dependencies'
  mkdirSync(fixtures, { recursive: true })
  const log = execFileSync(
    'dist/complete/src/lua',
    ['tests/dependencies.lua', 'dist/complete/handler.so', fixtures],
    { encoding: 'utf8' },
  )
  console.log('native oracle and compiler', log.trim())
  const previous = await rows()
  for (const line of log.trim().split('\n')) {
    const name = line.split('\t')[0]
    const path = fixtures + '/' + name + '.lua'
    const cli = spawnSync(
      'dist/complete/src/lua',
      ['lua/compile.lua', path, 'dist/complete/handler.so'],
      { encoding: 'utf8' },
    )
    assert.equal(cli.status, 1)
    assert.equal(cli.stdout, '')
    assert.match(cli.stderr, /不支持状态依赖/)
    await run(readFileSync(path, 'utf8').trim(), false)
    assert.match(await page.textContent('#message'), /不支持状态依赖/)
    assert.deepEqual(await rows(), previous)
    assert.equal(await page.textContent('#events'), 'A → B → A')
    assert.equal(await page.textContent('.portable'), layout(previous, [...'ABA'], null).text)
    console.log(name, 'CLI + Wasm rejected, history unchanged')
    await page.screenshot({ path: out + 'reject-' + name + '.png', fullPage: true })
  }
  await click(1)
  await check('continued', 'ABAB', 'B', ['Votes 6', 'Votes 14'])
  await run(
    source
      .replace(
        'return Button',
        `local by = step == 1 and 4 or 8
    local current = count
    return Button`,
      )
      .replace('count + step', 'count + by')
      .replace('.. count,', '.. current,'),
  )
  for (const i of [0, 1, 0]) await click(i)
  await check('static', 'ABA', 'A', ['Count 8', 'Count 8'])
  await run(source.replace('a(), b()', 'Column { b(), a() }, a(), b()'))
  for (const i of [2, 3, 1]) await click(i)
  await check('shared', 'CDB', 'B', ['Count 5', 'Count 2', 'Count 2', 'Count 5'])
  await run(source.replace('count = 0', 'count = 99').replace('Counter(1)', 'Counter(9)'))
  await click(0)
  for (let i = 0; i < 64; i++) await key('Enter')
  await check('bound', 'A'.repeat(64), 'A', ['Count 675', 'Count 99'])
  assert.match(await page.textContent('#usage'), /已满/)
  await page.click('#reset')
  await check('reset', '', null, ['Count 99', 'Count 99'])
  assert.deepEqual(errors, [])
  writeFileSync(out + 'lua.json', JSON.stringify(cases, null, 2))
} finally {
  server?.kill()
  await browser.close()
}
