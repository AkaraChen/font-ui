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
    ['replay','','0'], ['replay','24','420'], ['replay','24r','20'], ['replay','24rr','0']
  ]
  for (const [file,args,expected] of tests) {
    const source=readFileSync('tests/dashboard-lua/'+file+'.lua','utf8')
    const result = await page.evaluate(async ({source,args})=>{
      const module = performance.getEntriesByType('resource').find(e=>e.name.includes('port.mjs?'))
      const {wire,measure,node} = await import(module.name)
      const committed=node.data
      try {
        const stream=measure(wire(source,args))
        const i=stream.indexOf(3)
        if (i<0 || stream.at(-1)!==0) throw Error('Not a complete text frame')
        return {text:String.fromCharCode(...stream.slice(i+4,stream.indexOf(12,i+4))), probe:probes.at(-1)}
      } finally { node.data=committed }
    },{source,args})
    log.cases.push({file,args,expected,...result})
    assert.equal(result.probe.source,source)
    assert.deepEqual(result.probe.args ?? result.probe.event,args)
    assert.equal(result.text,expected)
  }
  assert.deepEqual(log.requests,[])
  log.audit=await audit(page)
  console.log(log.cases.length,log.audit)
} finally {
  writeFileSync(dir+'direct.json',JSON.stringify(log,null,2))
  await browser.close()
}
