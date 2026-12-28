// Feed independent string arguments and old-style events through the
// existing native dashboard port, on the very same offline Text node.
import { chromium } from 'playwright'
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import assert from 'node:assert/strict'
import { audit, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const dir = 'test-results/standard-dashboard/'
mkdirSync(dir,{recursive:true})
const url = await dashboardSite(process.argv[2])
const browser = await chromium.launch({ args:['--js-flags=--jitless'] })
const page = await browser.newPage({ viewport:{width:1440,height:820} })
const log = {url,version:browser.version(),requests:[],cases:[]}
try {
  await instrument(page)
  await page.goto(url)
  await page.waitForFunction(()=>seen.length || document.querySelector('.retry'),null,{timeout:240000})
  assert.ok(await page.evaluate(()=>seen[0]?.targets),await page.title())
  await page.context().setOffline(true)
  page.on('request',r=>log.requests.push(r.url()))
  const tests = [
    ['input',[],'missing'], ['input',[''],''], ['input',['420'],'420'],
    ['input',['007'],'007'], ['input',['") error("code") --'],'") error("code") --'],
    ['router',['420','r'],'20'], ['router',['20','2'],'20'],
    ['replay','','0'], ['replay','24','420'], ['replay','24r','20'], ['replay','24rr','0'],
    ['action-key','q','2']
  ]
  for (const [file,args,expected] of tests) {
    const source=readFileSync('tests/dashboard-lua/'+file+'.lua','utf8')
    const result = await page.evaluate(async ({source,args})=>{
      const module = performance.getEntriesByType('resource').find(e=>e.name.includes('port.mjs?'))
      const {wire,measure,node,displayRun} = await import(module.name)
      const committed=node.data
      try {
        const stream=measure(wire(source,args))
        const i=stream.indexOf(3)
        if (i<0 || stream.at(-1)!==0) throw Error('Not a complete text frame')
        return {text:String.fromCharCode(...stream.slice(i+4,stream.indexOf(12,i+4))), probe:probes.at(-1)}
      } finally { displayRun(committed) }
    },{source,args})
    log.cases.push({file,args,expected,...result})
    assert.equal(result.probe.source,source)
    assert.deepEqual(result.probe.args ?? result.probe.event,args)
    assert.equal(result.text,expected)
  }
  // Keep the 8192/12288 boundary observable. A missing start cell is
  // neither a successful empty string nor the page named "0".
  log.budgets=await page.evaluate(async source=>{
    const url=performance.getEntriesByType('resource').find(e=>e.name.includes('port.mjs?')).name
    const {wire,measure,node,displayRun}=await import(url)
    const before=node.data
    try {
      const raw=wire(source,'24rr').replace(/\u01b0+$/,'')
      return [8192,12288,16384].map(fuel=>{
        try {
          return {fuel,marks:measure(raw+'\u01b0'.repeat(fuel))}
        } catch(e) {
          if (!e.emptyPrefix) throw e
          return {fuel,error:e.message}
        }
      })
    } finally { displayRun(before) }
  }, readFileSync('tests/dashboard-lua/replay.lua','utf8'))
  const expected=log.cases.find(c=>c.args==='24rr').probe.marks
  for (const run of log.budgets)
    if (run.error) assert.equal(run.fuel,8192)
    else assert.deepEqual(run.marks,expected)
  log.clicks=[]
  for (const file of ['action-fields','action-index']) {
    const source=readFileSync('tests/dashboard-lua/'+file+'.lua','utf8')
    let count=await page.evaluate(() => seen.length)
    await page.evaluate(source => {
      const clipboardData=new DataTransfer()
      clipboardData.setData('text/plain',source)
      dispatchEvent(new ClipboardEvent('paste',{clipboardData}))
    },source)
    for (const [args,expected] of [['','0'],['M','03'],['Mq','032'],['MqM','0323'],['MqMz','03231']]) {
      if (args) {
        const key=args.at(-1)
        const hit=await page.evaluate(k=>displayed.targets.find(t=>t.key===k),key)
        await page.mouse.click(hit.x+hit.w/2,hit.y+hit.h/2)
      }
      await page.waitForFunction(n=>seen.length>n,count++,{timeout:120000})
      const {frame,probe,display}=await page.evaluate(()=>({
        frame:seen.at(-1),probe:probes.at(-1),display:document.querySelector('main').textContent
      }))
      assert.ok(!frame.error,frame.error)
      assert.deepEqual(frame.targets.map(t=>t.key),['M','q','z'])
      assert.equal(frame.runs[0].text,expected)
      assert.equal(probe.source,source)
      assert.equal(probe.event,args)
      log.clicks.push({file,args,expected,probe,frame,display})
      await page.screenshot({path:dir+file+'-'+(args||'start')+'.png'})
    }
  }
  assert.deepEqual(log.requests,[])
  log.audit=await audit(page)
  console.log(log.cases.length,log.audit)
} finally {
  writeFileSync(dir+'direct.json',JSON.stringify(log,null,2))
  await browser.close()
}
