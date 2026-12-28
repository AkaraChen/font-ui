// Change the actual Lua continuations on an offline page. Capture both
// the raw Range records and their use, including cached replies.
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { chromium } from 'playwright'
import { instrument, audit, fonts } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const dir = 'test-results/standard-dashboard/schedule/'
mkdirSync(dir,{recursive:true})
const url = await dashboardSite(process.argv[2])
const browser = await chromium.launch({args:['--js-flags=--jitless']})
const page = await browser.newPage({viewport:{width:1440,height:820}})
const log = {url,version:browser.version(),frames:[],requests:[]}
const save = (name,data) => writeFileSync(dir+name,data)
const methods = new Map(readFileSync('dist/standard-dashboard/schedule.txt','utf8').split('\x1e').map(s=>s.split('\x1f')))
const lua = file => file.startsWith('lua/schedule/') ? methods.get(file.split('/').pop()) :
  readFileSync('standard/dashboard/'+file+'.lua','utf8')
const module = (name,...files) => '\x1e'+name+'\x1f'+files.map(lua).join('\n')
const hit = (f,key) => f.targets.find(t=>t.key===key)
let count = 0

async function frame(name) {
  await page.waitForFunction(n => seen.length>n || document.querySelector('.retry'), count,{timeout:180000})
  const {n, f, steps, text} = await page.evaluate(()=>({
    n:seen.length,f:seen.at(-1),steps:window.trace?.splice(0),text:document.querySelector('main').textContent
  }))
  assert.ok(f && !f.error,f?.error || text.slice(0,200))
  assert.equal(n,++count)
  await page.screenshot({path:dir+name+'.png',fullPage:true})
  log.frames.push({name:'schedule/'+name,...f})
  save(name+'.txt',text)
  if (steps) save(name+'.json.gz',gzipSync(JSON.stringify(steps)))
  console.log(name,f.width,f.targets.length,steps?.length)
  return {f,steps,text}
}
async function paste(name,source) {
  save(name+'.lua.txt',source)
  await page.evaluate(value=>{
    const clipboardData=new DataTransfer()
    clipboardData.setData('text/plain',value)
    dispatchEvent(new ClipboardEvent('paste',{clipboardData}))
  },source)
  return frame(name)
}
async function click(before,key,name) {
  const t = hit(before.f,key)
  assert.ok(t && t.y+t.h<=820,key)
  await page.mouse.click(t.x+t.w/2,t.y+t.h/2)
  return frame(name)
}
function chart({steps,f},count,height) {
  const plots = steps.filter(s=>s.action==='chart')
  assert.equal(plots.length,1)
  const {x,y,input,records} = plots[0]
  assert.equal(input.height,height)
  assert.ok(x>=0 && y>=0 && x+input.width<=f.width && y+height<=f.height)
  assert.deepEqual(input.series.map(s=>s.values.length),[count,count])
  assert.equal(records.filter(r=>r.kind==='path').length,4)
  for (const r of records) {
    if (r.kind==='path') {
      assert.ok(r.points.length>0)
      for (const [dx,dy] of r.points)
        assert.ok(dx>=0 && dx<input.width && r.y+dy/4>=0 && r.y+dy/4<=height,JSON.stringify([dx,dy,input.width,r.y]))
    } else assert.ok(r.width<=input.width && r.y>=0 && r.y<=height)
  }
  return input
}
try {
  await instrument(page)
  const raw = page.waitForResponse(r=>r.url().includes('/app.txt'))
  await page.goto(url)
  const source = await (await raw).text()
  const init = await frame('initial')
  log.fonts = await fonts(page)
  await page.context().setOffline(true)
  page.on('request',r=>log.requests.push(r.url()))
  await page.evaluate(async () => {
    window.trace = []
    const mod = performance.getEntriesByType('resource').find(e=>e.name.includes('/flow.mjs?'))
    const {observe} = await import(mod.name)
    observe(e=>trace.push(e))
    window.clicks = []
    addEventListener('click',e=>clicks.push([e.isTrusted,e.clientX,e.clientY]),true)
  })
  const original = await paste('original',source)
  assert.equal(init.text,original.text)
  const visitors = chart(original,90,192)
  assert.deepEqual(visitors.series.map(s=>s.values.at(-1)),[355,616])
  const cells = result => result.steps.filter(s=>s.action==='cell' && s.id==='c').map(s=>+s.field)
  assert.deepEqual(cells(original),[7,2,4,5,6,1])
  const order = result=>result.steps.filter(s=>s.action==='measure' && s.text).map(s=>s.text)
  const change = module('@measure','lua/schedule/measure').replace('item="forward"','item="reverse"')
  const reverse = await paste('reverse',source+change)
  assert.notDeepEqual(order(reverse),order(original))
  assert.equal(reverse.text,original.text)
  assert.deepEqual(reverse.f.targets,original.f.targets.map((t,i)=>({...t,generation:reverse.f.targets[i].generation})))
  const swap = module('@rows','lua/schedule/rows').replace('i // width + 1','rows - i // width')
  const flipped = await paste('flipped',source+swap)
  assert.ok(hit(flipped.f,'c').y > hit(flipped.f,'k').y)
  assert.ok(hit(original.f,'c').y < hit(original.f,'k').y)
  assert.equal(hit(flipped.f,'c').label,hit(original.f,'c').label)
  const binding = module('@binding','lua/schedule/binding').replace('column=tonumber(field)+1',
    'column=field == "0" and 10 or tonumber(field)+1')
  const rebound = await paste('rebound',source+binding)
  assert.ok(rebound.f.runs.some(r=>r.text==='Reviewer: Eddie Lake'))
  assert.ok(!rebound.f.runs.some(r=>r.text==='Cover page'))
  assert.deepEqual(cells(rebound),[7,2,4,5,6,10])
  const noHits = module('@paint','lua/schedule/paint').replace('hit == "1"','hit == "off"')
  const quiet = await paste('without-hits',source+noHits)
  assert.equal(quiet.f.targets.length,0)
  assert.deepEqual(quiet.f.runs,original.f.runs)
  const normal = await paste('normal',source)
  assert.equal(normal.text,original.text)
  await page.setViewportSize({width:930,height:820})
  const narrow = await frame('narrow')
  assert.deepEqual(cells(narrow),[7,1,10,2,8,9])
  assert.ok(narrow.f.runs.some(r=>r.text==='Reviewer: Eddie Lake'))
  assert.ok(narrow.steps.some((v,i,a)=>v.action==='constraint' && a[i+1]?.action==='measure' &&
    a[i+1].demand===-1 && a[i+1].width===v.w))
  const changed = await click(narrow,'w','week')
  chart(changed,7,192)
  const work = source.replace('    Page(),','') + module('work','examples/workload-page') +
    module('work.chart','lua/framework/layers','lua/framework/chart','examples/workload')
  const all = await paste('work',work)
  const jobs = chart(all,10,160)
  assert.equal(jobs.maximum,40)
  assert.deepEqual(jobs.series[0].values,[8,12,18,25,14,10,36,16,6,22])
  const fewer = await click(all,'x','filtered')
  const filtered = chart(fewer,6,160)
  assert.deepEqual(filtered.series[0].values,[8,25,14,36,16,22])
  assert.deepEqual(filtered.series[1].values,[12,30,20,40,20,28])
  assert.ok(hit(fewer.f,'c') && !hit(fewer.f,'i'))
  const again = await click(fewer,'x','all')
  assert.deepEqual(chart(again,10,160),jobs)
  assert.equal(again.text,all.text)
  log.clicks = await page.evaluate(()=>clicks)
  assert.deepEqual(log.clicks.map(c=>c[0]),[true,true,true])
  assert.deepEqual(log.requests,[])
  log.audit = await audit(page)
} finally {
  save('frames.json',JSON.stringify(log,null,2))
  const trace = await page.evaluate(()=>({probes,queries:[...queries.values()],advances:Object.fromEntries(widths)}))
  save('inputs.json',JSON.stringify(trace))
  await browser.close()
}
