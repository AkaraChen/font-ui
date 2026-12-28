// Measure trusted input against actual compositor frames. Establish the
// reference images by replaying the same presses singly in the same page.
import { createHash } from 'node:crypto'
import { mkdirSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { chromium, firefox } from 'playwright'
import { audit, firstFrame, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const engine = process.env.ENGINE || 'chromium'
const out = process.env.SHOTS || 'test-results/burst-' + engine
mkdirSync(out, {recursive:true})
const url = await dashboardSite(process.argv[2])
const viewport = {width:1440,height:820}
const args = engine==='chromium' ? ['--js-flags=--jitless'] : []
const browser = await ({chromium,firefox})[engine].launch({args})
const page = await browser.newPage({viewport})
const log = {url, engine, viewport, version:browser.version(), args, requests:[], errors:[], frames:[], runs:[]}
const images = new Map()
const wait = n => page.waitForFunction(n => seen.length>=n, n, {timeout:120000})
const settle = () => page.evaluate(async () => {
  for (let i=0; i<15; i++) await new Promise(requestAnimationFrame)
})
try {
  page.on('pageerror', e=>log.errors.push(e.message))
  await page.addInitScript(()=>Object.defineProperty(window,'WebAssembly',{value:undefined,configurable:true}))
  await instrument(page)
  await page.addInitScript(()=>{
    window.presses = []
    addEventListener('pointerdown', e=>presses.push({stamp:e.timeStamp,at:performance.now(),
      trusted:e.isTrusted, count:seen.length, busy:document.querySelector('main').hasAttribute('aria-busy')}))
  })
  await page.goto(url)
  await firstFrame(page,120000)
  await page.context().setOffline(true)
  page.on('request', r=>log.requests.push(r.url()))
  const {origin,targets} = await page.evaluate(()=>({origin:performance.timeOrigin,targets:displayed.targets}))
  await page.screencast.start({size:viewport, quality:95, fps:60, onFrame:({data,timestamp})=>{
    const hash = createHash('sha256').update(data).digest('hex')
    if (!images.has(hash)) images.set(hash,{file:images.size+'.jpg',data})
    log.frames.push({at:timestamp-origin,received:Date.now()-origin,file:images.get(hash).file})
  }})
  await settle()
  const click = key => {
    const t = targets.find(t=>t.key===key)
    return page.mouse.click(t.x+t.w/2,t.y+t.h/2)
  }
  let n = 1
  for (const kind of ['first','serial','hot']) {
    const run = {kind,start:n-1,begin:log.frames.length}
    log.runs.push(run)
    for (const key of 'ABA') {
      await click(key)
      n++
      if (kind!=='serial' && n===run.start+2) {
        await page.waitForFunction(n => document.querySelector('main').hasAttribute('aria-busy') || seen.length>=n,n)
      } else if (kind==='serial') {
        await wait(n)
        await settle()
      }
    }
    await wait(n)
    await settle()
    run.end=log.frames.length
    await click('B')
    await wait(++n)
    await settle()
  }
  await page.screencast.stop()
  Object.assign(log,await page.evaluate(()=>({presses,states:seen.map(f=>({
    at:f.at, error:f.error, text:f.runs?.map(r=>r.text).join('')
  }))})))
  log.audit = await audit(page)
  assert.deepEqual(log.requests,[])
  assert.deepEqual(log.errors,[])
  assert.equal(log.states.length,n)
  assert.equal(log.presses.length,n-1)
  assert.ok(log.presses.every(p=>p.trusted))
  for (const [j, s] of log.states.entries()) {
    assert.ok(!s.error)
    assert.ok(s.text.includes([1,2].includes(j%4)?'$1,111.11':'$1,250.00'))
    assert.ok(s.text.includes(j%4>=2?'1,543':'1,234'))
  }
  const serial = log.runs[1].start
  const refs = Array.from({length:3},(_,i)=>
    log.frames.findLast(f=>f.at<log.presses[serial+i+1].stamp && f.at>=log.states[serial+i+1].at)?.file)
  assert.equal(new Set(refs).size,3)
  assert.ok(refs.every(Boolean))
  for (const run of log.runs) {
    const {start} = run
    const frames = log.frames.slice(run.begin,run.end)
    run.steps = refs.map((file,i)=>{
      const p = log.presses[start+i]
      const commit = log.states[start+i+1].at
      const frame = frames.find(f=>f.at>=commit && f.file===file)
      return {key:'ABA'[i],file,down:p.stamp,commit,at:frame?.at,wait:frame && frame.at-p.stamp,busy:p.busy}
    })
    console.log(run.kind,run.steps.map(s=>s.wait?.toFixed(1)),run.steps.map(s=>s.busy))
    assert.ok(run.steps.every((s,i,a)=>s.at && (!i || s.at>a[i-1].at)), 'Missing '+run.kind+' presentation')
  }
} finally {
  for (const {file,data} of images.values()) writeFileSync(out+'/'+file,data)
  writeFileSync(out+'/burst.json',JSON.stringify(log,null,2))
  await browser.close()
}
