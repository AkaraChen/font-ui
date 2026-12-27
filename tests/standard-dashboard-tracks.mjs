// Exercise conditional track roots in a complete offline Dashboard. Read
// the exact program delivered by the site, including when using an IP URL.
import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { audit, instrument, fonts, extra, handler } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const dir = 'test-results/standard-dashboard/tracks/'
mkdirSync(dir, {recursive:true})
const url = await dashboardSite(process.argv[2])
const browser = await chromium.launch({
  args:['--js-flags=--jitless'], ignoreDefaultArgs:['--hide-scrollbars']
})
const page = await browser.newPage({viewport:{width:1440,height:820}, hasTouch:true})
const log = {url, version:browser.version(), frames:[], requests:[]}
const save = (name, value) => writeFileSync(dir+name, value)
const target = (f, k) => f.targets.find(t => t.key === k)
const has = (f, text) => f.runs.some(r => r.text === text)
const labels = {A:'Total Revenue', B:'New Customers', C:'Active Accounts', D:'Growth Rate', Z:'Incoming'}
const size = width => page.setViewportSize({width:width+15,height:820})
async function paste(name, value) {
  save(name+'.lua.txt',value)
  await page.evaluate(source => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain',source)
    dispatchEvent(new ClipboardEvent('paste',{clipboardData}))
  },value)
}
async function click(frame, key) {
  const {x,y,w,h} = target(frame,key)
  await page.mouse.click(x+w/2,y+h/2)
}
let count = 0
async function next() {
  await page.waitForFunction(n => seen.length > n || document.querySelector('.retry'), count, {timeout:180000})
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  const result = await page.evaluate(() => {
    const main = document.querySelector('main')
    return {frame:seen.at(-1), n:seen.length, text:main.textContent,
      width:document.documentElement.clientWidth, style:main.style.width}
  })
  assert.equal(result.n,++count,result.frame?.error || 'Expected a single commit')
  return result
}
async function check(name,width,keys,focus) {
  const {frame:f,text,width:client,style} = await next()
  assert.ok(!f.error, f.error)
  assert.deepEqual([client,style,f.width,f.focus],[width,width+'px',width,focus])
  const cards = f.targets.filter(t => t.key in labels)
  assert.equal(cards.map(t => t.key).join(''),keys)
  for (const [k,title] of Object.entries(labels)) {
    assert.equal(has(f,title),keys.includes(k),title)
    const t = target(f,k)
    if (!t) continue
    assert.ok(t.x >= 0 && t.x+t.w <= width && t.w > 0 && t.h > 0)
    const r = f.runs.find(r => r.text === title)
    assert.ok(r.x >= t.x && r.x < t.x+t.w && r.y >= t.y && r.y < t.y+t.h)
    for (const other of cards) if (other !== t)
      assert.ok(t.x+t.w <= other.x || other.x+other.w <= t.x ||
        t.y+t.h <= other.y || other.y+other.h <= t.y, name+' overlapping '+k+other.key)
  }
  save(name+'.txt',text)
  await page.screenshot({path:dir+name+'.png'})
  log.frames.push({name:'tracks/'+name,...f})
  console.log(name,width,keys,focus)
  return f
}
try {
  await instrument(page)
  await page.addInitScript(() => {
    window.presses = []
    for (const type of ['pointerdown','pointerup','click']) addEventListener(type, e => {
      presses.push({type, trusted:e.isTrusted, x:e.clientX, y:e.clientY, width:displayed.width,
        focus:displayed.focus, revision:displayed.revision})
    },true)
  })
  const raw = page.waitForResponse(r => r.url().includes('/app.txt'))
  await page.goto(url)
  const program = await (await raw).text()
  await check('init',1425,'ABCD')
  await page.context().setOffline(true)
  page.on('request', r => log.requests.push(r.url()))
  const root = 'port="cards", bind='
  const limit = 'port="cards", minWidth="1400", bind='
  await paste('first',program.replace(root,limit))
  const initial = await check('optional',1425,'ABCD')
  await size(1300)
  const compact = await check('hidden-after',1300,'BCD')
  assert.deepEqual([...'BCD'].map(k => {
    const {x,y,w} = target(compact,k)
    return [x,y,w]
  }),[[273,81,493],[782,81,494],[273,274,493]])
  assert.ok(!has(compact,'$1,250.00') && has(compact,'1,234'))
  await page.mouse.click(408,170)
  const clicked = await check('ghost-end',1300,'BCD','B')
  assert.ok(has(clicked,'1,543') && !has(clicked,'$1,111.11'))

  await size(1400)
  const edge = await check('inclusive',1400,'ABCD','B')
  assert.notEqual(target(edge,'A').generation,target(initial,'A').generation)
  assert.ok(has(edge,'$1,250.00') && has(edge,'1,543'))
  await click(edge,'A')
  assert.ok(has(await check('focus',1400,'ABCD','A'),'$1,111.11'))
  await size(1399)
  const hidden = await check('below',1399,'BCD')
  assert.ok(!has(hidden,'$1,111.11'))
  await size(1400)
  const again = await check('back',1400,'ABCD')
  assert.ok(has(again,'$1,111.11'))
  // Release over B after the painted A has disappeared. Tab drains the
  // queue and distinguishes a revoked press from an accidental activation.
  await page.mouse.move(408,170)
  await page.mouse.down()
  await size(1300)
  await check('held',1300,'BCD')
  await page.mouse.up()
  await page.keyboard.press('Tab')
  const released = await check('released',1300,'BCD','8')
  assert.ok(has(released,'1,543') && !has(released,'1,234'))

  const change = (key,condition) => program.split('\x1e').map(row =>
    row.startsWith('cards/'+key+'+') ? row.replace(root,'port="cards", '+condition+', bind=') : row
  ).join('\x1e')
  await paste('middle',change('b','minWidth="1400"'))
  const middle = await check('middle',1300,'ACD')
  for (const [a,b] of [['A','B'],['C','C'],['D','D']]) {
    const t = target(middle,a), ref = target(compact,b)
    assert.deepEqual([t.x,t.y,t.w],[ref.x,ref.y,ref.w])
  }
  await click(middle,'C')
  assert.ok(has(await check('middle-click',1300,'ACD','C'),'40,603'))
  await size(1425)
  await check('full',1425,'ABCD','C')

  // Only the width granted by the ruler changes here. A fresh assignment
  // for three visible roots must still honor the Lua-defined mirror.
  await paste('mirror',change('c','above="280"').replace('inset=slot','inset=cols+1-slot'))
  const mirror = await check('mirror',1425,'ABD')
  assert.equal(target(mirror,'D').x,target(initial,'B').x)
  await click(mirror,'s')
  const folded = await check('fold',1425,'ABCD','s')
  assert.ok(target(folded,'C').w >= 280)
  await click(folded,'C')
  const active = await check('fold-click',1425,'ABCD','C')
  assert.ok(has(active,'40,603'))
  await click(active,'s')
  await check('expand',1425,'ABD','s')

  // The relation may shrink without a viewport change. The old coordinates
  // of A now belong to B. Clicking there must restore A without toggling it.
  await paste('dynamic',change('a','hidden="monthB"'))
  const dynamic = await check('dynamic',1425,'ABCD')
  await click(dynamic,'B')
  const shifted = await check('shifted',1425,'BCD','B')
  assert.equal(target(shifted,'B').x,target(dynamic,'A').x)
  assert.equal(target(shifted,'B').generation,target(dynamic,'B').generation)
  assert.ok(has(shifted,'1,543') && !has(shifted,'$1,250.00'))
  await click(dynamic,'A')
  const returned = await check('restored',1425,'ABCD','B')
  assert.notEqual(target(returned,'A').generation,target(dynamic,'A').generation)
  assert.ok(has(returned,'1,234') && has(returned,'$1,250.00'))

  const fifth = extra.replace(root,'port="cards", above="720", bind=')
  await paste('fifth',[program,fifth,handler].join('\x1e'))
  const five = await check('fifth',1425,'ABCD')
  assert.ok(!has(five,'Compact') && !has(five,'Expanded'))
  assert.equal(target(five,'A').w,365)
  assert.equal(target(five,'D').x,target(five,'A').x)
  assert.ok(target(five,'D').y > target(five,'A').y)
  await paste('empty',program.replaceAll(root,'port="cards", above="720", bind='))
  const empty = await check('empty',1425,'')
  assert.ok(has(empty,'Total Visitors') && target(empty,'c'))

  // Invalid source and lane references must still abort the entire commit,
  // even when a previous member of this plan would have been hidden.
  log.errors = []
  const before = await page.evaluate(() => document.querySelector('main').textContent)
  for (const [name,field] of [['source','column=i+1, inset=slot'],['lane','column=i, inset=cols+1']]) {
    await paste(name,change('a','above="720"').replace('column=i, inset=slot',field))
    const {frame,text} = await next()
    assert.equal(frame.error,'Invalid track')
    assert.equal(text,before)
    log.errors.push(frame)
  }
  await click(empty,'s')
  await check('rollback',1425,'','s')
  log.fonts = await fonts(page)
  assert.deepEqual(log.fonts.map(f => f.familyName),['Standard Lua UI'])
  log.audit = await audit(page)
  log.presses = await page.evaluate(() => presses)
  assert.ok(log.presses.every(p => p.trusted))
  assert.deepEqual(log.requests,[])
  const trace = await page.evaluate(() => ({
    probes:probes.filter(r => r.source.includes('local function Metrics(') || r.source.includes('port="cards"')),
    queries:[...queries.values()].filter(r => [1,3,4,19,20,21,23].includes(r.input.codePointAt(0)-0xf9100))
  }))
  const assignments = trace.probes.filter(r => r.args?.[0] === 'assign')
  for (const args of ['assign,3,2','assign,3,4','assign,4,3','assign,0,4'])
    assert.ok(assignments.some(r => r.args.join() === args && r.end === 130),args)
  assert.ok(assignments.some(r => r.args.join() === 'assign,3,4' && r.source.includes('inset=cols+1-slot')))
  save('inputs.json',JSON.stringify(trace))
} finally {
  save('frames.json',JSON.stringify(log,null,2))
  await browser.close()
}
