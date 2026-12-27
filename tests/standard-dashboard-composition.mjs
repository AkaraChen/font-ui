// Exercise a queued input during subdivision, then replace only Lua.
// Neither the new port graph nor these captions occur in the application.
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { audit, instrument, fonts } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const dir = 'test-results/standard-dashboard/'
const url = await dashboardSite(process.argv[2])
const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const page = await browser.newPage({ viewport: { width: 1440, height: 820 } })
const report = { version: browser.version(), url, frames: [], requests: [] }
try {
  await instrument(page)
  const wait = async n => {
    await page.waitForFunction(count => seen.length >= count, n, { timeout: 120000 })
    const frames = await page.evaluate(() => seen)
    for (const f of frames) assert.ok(!f.error, f.error)
    report.frames = frames
    return frames[n-1]
  }
  const shot = name => page.screenshot({path:dir+'composition-'+name+'.png', fullPage:true})
  const paste = program => page.evaluate(s => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', s)
    dispatchEvent(new ClipboardEvent('paste', {clipboardData}))
  },program)
  const has = (f,s) => f.runs.some(run => run.text === s)
  const click = async (frame,key) => {
    const {x,y,w,h} = frame.targets.find(t => t.key === key)
    await page.mouse.click(x+w/2, y+h/2)
  }
  await page.goto(url)
  const initial = await wait(1)
  await page.context().setOffline(true)
  page.on('request', r => report.requests.push(r.url()))
  await page.evaluate(() => {
    const main = document.querySelector('main')
    const watch = new MutationObserver(() => {
      if (!main.hasAttribute('aria-busy')) return
      watch.disconnect()
      window.injected = { at:performance.now(), before:seen.length, length:main.firstChild.length }
      for (const k of 'ABA') {
        const {x,y} = displayed.targets.find(t => t.key === k)
        main.dispatchEvent(new MouseEvent('click', {clientX:x+8, clientY:y+8}))
      }
    })
    watch.observe(main,{attributes:true,attributeFilter:['aria-busy']})
  })
  await click(initial,'t')
  await wait(5)
  report.injected = await page.evaluate(() => injected)
  assert.equal(report.injected.before,1)
  assert.equal(report.injected.length, initial.length)
  const [,thirty,a,b,aba] = report.frames
  assert.ok(has(thirty,'8,192') && has(a,'$1,111.11') && has(b,'1,543'))
  assert.ok(has(aba,'$1,250.00') && has(aba,'1,543') && has(aba,'8,192'))
  await shot('queued')
  const rows = readFileSync('dist/standard-dashboard/app.txt','utf8').split('\x1e')
  const card = key => rows.find(r => r.startsWith('cards/'+key+'+'))
  const extra = `new\x1flocal caption = "Incoming"
Action("Y", function() caption = "Archived" end)
return function()
  return Column { port="cards", bind="extraZ", onClick="Z", padding=12, fill="shade",
    Row { gap=9, Text(caption,"title"), Text("48","large") },
    Column { below="720", Text("Compact") },
    Column { above="720", Text("Expanded") } }
end`
  const handler = `switch\x1flocal id = ""
Action("Z", function() id = "Z" end)
return function() return Row { channel="extra", listen="Z", toggle=id } end`
  const program = [...rows,extra,handler].join('\x1e')
  await paste(program)
  const five = await wait(6)
  assert.ok(has(five,'Incoming') && has(five,'25,210') && has(five,'1,234'))
  assert.ok('ABCDZ'.split('').every(k => five.targets.some(t => t.key === k)))
  await shot('five')
  const small = [
    'root\x1freturn function() return Column {gap=8, Column {slot="cards"}} end',
    extra,card('c'),card('a'),handler,rows.find(r => r.startsWith('events/period\x1f'))
  ].join('\x1e')
  // An old A click must not survive the remount, even with the same key.
  await page.evaluate(({source,t}) => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', source)
    dispatchEvent(new ClipboardEvent('paste', {clipboardData}))
    document.querySelector('main').dispatchEvent(new MouseEvent('click',{clientX:t.x+8,clientY:t.y+8}))
  },{source:small,t:five.targets.find(t=>t.key==='A')})
  const three = await wait(7)
  assert.equal(three.targets.map(t => t.key).join(''),'ZCA')
  await click(three,'Z')
  const active = await wait(8)
  assert.ok(has(active,'Archived') && has(active,'$1,250.00'))
  for (const [i,width] of [719,720].entries()) {
    await page.setViewportSize({width,height:820})
    const frame = await wait(9+i)
    assert.equal(frame.width,width)
    assert.ok(has(frame, i ? 'Expanded':'Compact') && has(frame,'Archived'))
    await shot(String(width))
  }
  await page.keyboard.press('r')
  const reset = await wait(11)
  assert.ok(has(reset,'Incoming') && !has(reset,'Archived'))
  report.fonts = await fonts(page)
  assert.deepEqual(report.fonts.map(f=>f.familyName),['Standard Lua UI'])
  report.audit = await audit(page)
  assert.deepEqual(report.requests,[])
  console.log(report.injected,report.frames.length,report.audit)
} finally {
  writeFileSync(dir+'composition.json',JSON.stringify(report,null,2))
  await browser.close()
}
