// Exercise the real workload component after the original Dashboard has
// loaded. Only its appended Lua changes. No diagnostic paints on the page.
import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'
import { audit, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const dir = 'test-results/standard-dashboard/bounds/'
mkdirSync(dir,{recursive:true})
const save = (name,data) => writeFileSync(dir+name,data)
const lua = file => readFileSync('standard/dashboard/'+file+'.lua','utf8')
const url = await dashboardSite(process.argv[2])
const browser = await chromium.launch({args:['--js-flags=--jitless']})
const viewport = {width:390,height:844}
const page = await browser.newPage({viewport,deviceScaleFactor:2,isMobile:true,hasTouch:true})
const log = {url,version:browser.version(),viewport,frames:[],rejected:[],requests:[]}
const hit = (f,key) => f.targets.find(t=>t.key===key)
let count = 0

async function snapshot(name) {
  await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
  const s = await page.evaluate(()=>({
    f:displayed, text:document.querySelector('main').textContent, scroll:scrollY,
    busy:document.querySelector('main').hasAttribute('aria-busy'),
    charts:window.plots?.splice(0) || [], n:seen.length, last:seen.at(-1)
  }))
  assert.ok(!s.busy && s.n===count)
  s.png = await page.screenshot({path:dir+name+'.png'})
  return s
}

async function commit(name,action) {
  await action()
  await page.waitForFunction(n=>seen.length>n,count,{timeout:180000})
  count++
  const s = await snapshot(name)
  assert.ok(!s.last.error,s.last.error)
  log.frames.push({name:'bounds/'+name,...s.f})
  save(name+'.txt',s.text)
  save(name+'.json.gz',gzipSync(JSON.stringify(s.charts)))
  console.log(name,s.f.width,s.f.height,s.f.targets.length,s.scroll)
  return s
}

async function paste(name,body) {
  save(name+'.lua.txt',body)
  await page.evaluate(value=>{
    const clipboardData=new DataTransfer()
    clipboardData.setData('text/plain',value)
    dispatchEvent(new ClipboardEvent('paste',{clipboardData}))
  },body)
}

async function reject(name,body,prior,error='Invalid path bounds') {
  await paste(name,body)
  await page.waitForFunction(n=>seen.length>n,count,{timeout:90000})
  count++
  const s = await snapshot(name)
  assert.equal(s.last.error,error,name)
  assert.equal(s.charts.length,0,'no partial chart')
  assert.deepEqual(s.f,prior.f)
  assert.equal(s.scroll,prior.scroll)
  assert.ok(s.text===prior.text && s.png.equals(prior.png),'rollback '+name)
  log.rejected.push({name,...s.last,scroll:s.scroll,focus:s.f.focus,revisionBefore:s.f.revision})
  console.log(name,error,s.scroll)
}

function tap(s,key,name) {
  const t = hit(s.f,key)
  return commit(name,()=>page.touchscreen.tap(t.x+t.w/2,t.y+t.h/2-s.scroll))
}

try {
  await instrument(page)
  const raw = page.waitForResponse(r=>r.url().includes('/app.txt'))
  await page.goto(url)
  const app = await (await raw).text()
  await page.waitForFunction(()=>seen.length,null,{timeout:180000})
  count=await page.evaluate(()=>seen.length)
  assert.equal(count,1)
  assert.ok(await page.evaluate(()=>!seen[0].error))
  await page.context().setOffline(true)
  page.on('request',r=>log.requests.push(r.url()))
  await page.evaluate(async()=>{
    window.presses=[]
    addEventListener('click',e=>presses.push([e.isTrusted,e.clientX,e.clientY,scrollY]),true)
    window.plots=[]
    const file=performance.getEntriesByType('resource').find(e=>e.name.includes('/flow.mjs?'))
    const {observe}=await import(file.name)
    observe(s=>{if(s.action==='chart')plots.push(s)})
  })
  const layers=lua('lua/framework/layers')
  const program = code=>app.replace('    Page(),','')+'\x1ework\x1f'+lua('examples/workload-page')+
    '\x1ework.chart\x1f'+[code,lua('lua/framework/chart'),lua('examples/workload')].join('\n')
  const work=program(layers)
  const shifted=program(layers.replaceAll('Path(1,height,','Path(1,height + 96,'))
  assert.equal(shifted.split('Path(1,height + 96,').length,3)
  const all=await commit('work',()=>paste('work',work))
  const filtered=await tap(all,'x','filtered')
  assert.equal(filtered.charts[0].input.series[0].values.length,6)
  assert.ok(hit(filtered.f,'c') && !hit(filtered.f,'i'))
  await reject('offset',shifted,filtered)
  const again=await tap(filtered,'x','all')
  assert.ok(again.text===all.text && again.png.equals(all.png))
  assert.equal(again.charts[0].input.series[0].values.length,10)
  await reject('offset-all',shifted,again)

  // Every anchor is inside for these two requests. Only the bottom of
  // the solid fill or the top of a rounded cap crosses the boundary.
  const change=(from,to)=>program(layers.replace(from,to))
  await reject('fill',change('Path(1,height,0,2)','Path(1,height+1,0,2)'),again)
  await reject('cap',change('Path(1,height,1,-1)','Path(1,height-5,1,-1)'),again)
  await reject('wash',change('Path(-2,0,0,height)','Path(-2,1,0,height-1)'),again,'Invalid plane bounds')
  const inset=change('Path(1,height,1,-1)','Path(1,height-4,1,-1)')
  const inside=await commit('inset',()=>paste('inset',inset))
  assert.ok(inside.text!==all.text && !inside.png.equals(all.png))

  // Omit just the paint commands in Lua. The pixel delta must stay in
  // the grant, except for the explicit one-pixel baseline tick.
  const blank=program('local function Layers() return Column{} end')
  const clear=await commit('clear',()=>paste('clear',blank))
  assert.deepEqual(clear.f.runs,all.f.runs)
  assert.deepEqual(clear.charts[0].records,[])
  const empty=PNG.sync.read(clear.png)
  for (const [name,s] of [['work',all],['inset',inside]]) {
    const {x,y,input:{width,height},records}=s.charts[0]
    assert.ok(records.some(r=>r.mask===-1 && r.y===height && r.size===1))
    const image=PNG.sync.read(s.png)
    let changed=0, baseline=0
    for (let j=0;j<image.height;j++) for (let i=0;i<image.width;i++) {
      const k=(j*image.width+i)*4
      if (empty.data.readUInt32LE(k)===image.data.readUInt32LE(k)) continue
      assert.ok(i>=2*x && i<2*(x+width) && j>=2*y && j<2*(y+height+1),[name,i,j].join(' '))
      changed++
      if (j>=2*(y+height)) baseline++
    }
    assert.ok(changed>10000 && baseline>0)
    log[name]={x,y,width,height,changed,baseline}
  }

  await commit('restore',()=>paste('restore',work))
  await commit('short',()=>page.setViewportSize({width:390,height:540}))
  await page.evaluate(()=>scrollTo(0,128))
  const scrolled=await snapshot('scrolled')
  assert.ok(scrolled.scroll>0)
  await reject('scrolled-offset',shifted,scrolled)
  const checked=await tap(scrolled,'c','checked')
  assert.equal(hit(checked.f,'c').label,'Cover page, checked')
  assert.equal(hit(checked.f,'i').label,'Table of contents, unchecked')
  assert.equal(checked.scroll,scrolled.scroll)
  log.clicks=await page.evaluate(()=>presses)
  assert.deepEqual(log.clicks.map(c=>c[0]),[true,true,true])
  assert.deepEqual(log.requests,[])
  log.audit=await audit(page)
} finally {
  save('frames.json',JSON.stringify(log,null,2))
  const trace=await page.evaluate(()=>({probes,queries:[...queries.values()]}))
  save('inputs.json',JSON.stringify(trace))
  await browser.close()
}
