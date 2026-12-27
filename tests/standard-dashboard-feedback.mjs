// Use real browser pointer delivery while another action is shaping.
// The old hit must survive scrolling but expire when the source changes.
import { chromium } from 'playwright'
import { readFileSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { audit, firstFrame, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const url = await dashboardSite(process.argv[2])
const dir = 'test-results/standard-dashboard/'
const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const page = await browser.newPage({ viewport: { width:1440, height:820 } })
const requests = []
try {
  await instrument(page)
  await page.addInitScript(() => {
    window.inputs = []
    addEventListener('click', e => inputs.push({
      trusted:e.isTrusted, time:performance.now(), count:seen.length,
      busy:document.querySelector('main').hasAttribute('aria-busy'), scrollY
    }), true)
  })
  const wait = n => page.waitForFunction(n => seen.length >= n, n, { timeout:120000 })
  const busy = () => page.waitForFunction(() => document.querySelector('main').hasAttribute('aria-busy'))
  const shot = name => page.screenshot({path:dir+'feedback-'+name+'.png'})
  async function click(key) {
    const [x,y] = await page.evaluate(k => {
      const t = displayed.targets.find(t => t.key === k)
      return [t.x+t.w/2, t.y+t.h/2-scrollY]
    },key)
    assert.ok(y > 0 && y < 820, key)
    await page.mouse.click(x,y)
  }
  await page.goto(url)
  await firstFrame(page, 120000)
  await page.context().setOffline(true)
  page.on('request', r => requests.push(r.url()))
  await shot('ready')
  await click('t')
  await busy()
  await page.mouse.wheel(0, 170)
  const [x,y] = await page.evaluate(async () => {
    const start = performance.now()
    while (!scrollY || !displayed.repositioned) {
      if (performance.now() - start > 10000) throw Error('Missing scroll feedback')
      await new Promise(requestAnimationFrame)
    }
    const t = displayed.targets.find(t => t.key === '2')
    return [t.x+t.w/2, t.y+t.h/2-scrollY]
  })
  await page.mouse.click(x,y)
  await shot('shaping')
  await wait(3)
  await shot('route')
  const [initial, changed, route] = await page.evaluate(() => seen)
  assert.ok(changed.runs.some(r => r.text === '8,192'))
  assert.equal(route.route, '20')
  assert.equal(await page.evaluate(() => scrollY), 0)
  await page.keyboard.press('r')
  await wait(4)
  const a = await page.evaluate(() => displayed.targets.find(t => t.key === 'A'))
  await click('w')
  await busy()
  const paste = path => page.evaluate(source => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', source)
    dispatchEvent(new ClipboardEvent('paste', {clipboardData}))
  }, readFileSync(path, 'utf8'))
  // Replay the original monotonic counter before exercising the branching one.
  await paste('tests/standard-1337.lua')
  await page.mouse.click(a.x+a.w/2,a.y+a.h/2)
  await wait(6)
  await shot('remount')
  for (const k of 'ABA') await click(k)
  await wait(9)
  await shot('counter')
  const log = await page.evaluate(() => ({inputs, seen}))
  assert.equal(log.inputs.length, 7)
  assert.ok(log.inputs.every(e => e.trusted))
  assert.ok(log.inputs[1].busy && log.inputs[1].count === 1 && log.inputs[1].scrollY > 0)
  assert.ok(log.inputs[3].busy && log.inputs[3].count === 4)
  assert.deepEqual(log.seen[3].targets.map(t => t.key), initial.targets.map(t => t.key))
  assert.ok(log.seen[4].runs.some(r => r.text === '2,025'))
  assert.deepEqual(log.seen.slice(5).map(f => f.targets.map(t => t.label)), [
    ['Stars 0','Votes 0'], ['Stars 1','Votes 0'], ['Stars 1','Votes 5'], ['Stars 2','Votes 5']
  ])
  await paste('standard/app.lua')
  await wait(10)
  for (const k of 'ABA') await click(k)
  await wait(13)
  await shot('branch')
  log.branch = await page.evaluate(() => ({inputs:inputs.slice(7), seen:seen.slice(9)}))
  assert.equal(log.branch.inputs.length, 3)
  assert.ok(log.branch.inputs.every(e => e.trusted))
  assert.deepEqual(log.branch.seen.map(f => f.targets.map(t => t.label)), [
    ['Stars 0','Votes 0'], ['Stars 1','Votes 0'], ['Stars 1','Votes 5'], ['Stars 0','Votes 5']
  ])
  assert.deepEqual(requests, [])
  log.audit = await audit(page)
  log.version = browser.version()
  writeFileSync(dir+'feedback.json', JSON.stringify({url, requests, ...log},null,2))
  console.log(log.inputs)
} finally { await browser.close() }
