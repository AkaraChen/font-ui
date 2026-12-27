import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'
import { audit, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

// Every captured image must be an expected commit or differ from the
// preceding commit only inside the pending target. Compare RGBA, not PNG bytes.
function changes(before, after, box) {
  const a = PNG.sync.read(before), b = PNG.sync.read(after)
  let count = 0, left=a.width, top=a.height, right=0, bottom=0
  for (let i=0;i<a.data.length;i+=4) {
    if (a.data.readUInt32LE(i) === b.data.readUInt32LE(i)) continue
    const x = (i/4)%a.width, y = Math.floor(i/4/a.width)
    assert.ok(x>=box.x && x<box.x+box.w && y>=box.y && y<box.y+box.h,
      'Unrelated pixel at '+x+','+y+' while waiting for '+box.key)
    left=Math.min(x,left)
    top=Math.min(y,top)
    right=Math.max(x,right)
    bottom=Math.max(y,bottom)
    count++
  }
  return {count,left,top,right,bottom}
}

const dir = process.env.SHOTS || 'test-results/standard-dashboard/film'
mkdirSync(dir, {recursive:true})
const url = await dashboardSite(process.argv[2])
const viewport = {width:1440, height:820}
const args = ['--js-flags=--jitless', '--enable-unsafe-swiftshader', '--use-angle=swiftshader',
  '--enable-gpu', '--enable-gpu-rasterization', '--ignore-gpu-blocklist']
const browser = await chromium.launch({args, ignoreDefaultArgs:['--hide-scrollbars']})
const page = await browser.newPage({viewport,deviceScaleFactor:1})
const cdp = await page.context().newCDPSession(page)
const frames = [], acks = []
const log = {url,version:browser.version(),viewport,args,frames:[],requests:[],errors:[]}
const digest = data => createHash('sha256').update(data).digest('hex')
function inspect(bytes) {
  const {width,height,data} = PNG.sync.read(bytes)
  assert.equal(width,1440)
  assert.equal(height,820)
  const rail = createHash('sha256')
  let min=255, dark=0
  for (let y=0;y<700;y++) {
    const row = data.subarray(y*width*4,(y*width+239)*4)
    rail.update(row)
    for (let i=0;i<row.length;i+=4) {
      min = Math.min(row[i],min)
      if (row[i]<50) dark++
    }
  }
  return {hash:digest(data),rail:rail.digest('hex'),min,dark}
}
try {
  page.on('pageerror', e => log.errors.push(e.message))
  await instrument(page)
  await page.addInitScript(() => {
    window.inputs = []
    window.done = []
    window.busy = []
    addEventListener('pointerdown', e => inputs.push({trusted:e.isTrusted, stamp:e.timeStamp, x:e.clientX, y:e.clientY,
      commits:done.length, busy:document.querySelector('main').hasAttribute('aria-busy')}))
    addEventListener('presentation', ({detail:d}) => {
      if (!d.pending && !d.repositioned) done.push({at:performance.now(),width:d.width,length:d.length,error:d.error})
    })
    new MutationObserver(() => busy.push([performance.now(),document.querySelector('main').hasAttribute('aria-busy')]))
      .observe(document,{subtree:true,attributes:true,attributeFilter:['aria-busy']})
  })
  const settle = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  const wait = n => page.waitForFunction(n => seen.length>=n,n,{timeout:120000})
  await page.goto(url)
  await wait(1)
  assert.equal(await page.evaluate(()=>done[0].width),1425,'First commit must account for the gutter')
  await page.context().setOffline(true)
  page.on('request', r => log.requests.push(r.url()))
  await page.evaluate(() => scrollTo(0,65))
  await settle()
  const ref = await page.screenshot({path:dir+'/ready.png'})
  log.initial = inspect(ref)
  const {origin,width,targets} = await page.evaluate(() => ({
    origin:performance.timeOrigin,width:displayed.width,targets:displayed.targets.map(t=>({...t,y:t.y-scrollY}))
  }))
  assert.equal(width,1425)
  log.targets = targets
  cdp.on('Page.screencastFrame', ({data,metadata,sessionId}) => {
    acks.push(cdp.send('Page.screencastFrameAck',{sessionId}))
    frames.push({bytes:Buffer.from(data,'base64'),at:metadata.timestamp*1000-origin,scroll:metadata.scrollOffsetY})
  })
  await cdp.send('Page.startScreencast',{format:'png',everyNthFrame:1})
  await settle()
  async function click(key) {
    const t=targets.find(t=>t.key===key)
    const x=t.x+t.w/2,y=t.y+t.h/2
    assert.ok(y>0 && y<820,key)
    await page.mouse.click(x,y)
  }
  const refs = [ref]
  const actions = 'ABciciABABAtwci'
  let n=await page.evaluate(() => seen.length)
  const initial = n-1
  for (const key of 'ABciciAB') {
    await click(key)
    await wait(++n)
    await settle()
    refs.push(await page.screenshot({path:dir+'/ref-'+(n-initial-1)+'.png'}))
  }
  for(const key of 'ABA') await click(key)
  await wait(n+=3)
  await settle()
  await click('t')
  await page.waitForFunction(()=>document.querySelector('main').hasAttribute('aria-busy'))
  for (const key of 'wci') await click(key)
  await wait(n+=4)
  await settle()
  const end = await page.screenshot({path:dir+'/end.png'})
  await cdp.send('Page.stopScreencast')
  await Promise.all(acks)
  Object.assign(log, await page.evaluate(() => ({inputs,busy,done,
    states:seen.map(f => ({labels:f.targets.map(t=>t.label),text:f.runs.map(r=>r.text).join('')}))})))
  // Obtain independent full-frame references by walking the last three
  // transitions backwards, one trusted click and settled capture at a time.
  const back = []
  for (const key of 'ict') {
    await click(key)
    await wait(n+back.length+1)
    await settle()
    back.unshift(await page.screenshot({path:dir+'/ref-'+(14-back.length)+'.png'}))
  }
  refs.push(refs[1], refs[2], refs[7], ...back, end)
  log.audit = await audit(page)
  frames.sort((a,b) => a.at-b.at)
  for(const [i,f] of frames.entries()) {
    const file=i+'.png'
    writeFileSync(dir+'/'+file,f.bytes)
    log.frames.push({file,at:f.at,scroll:f.scroll,...inspect(f.bytes)})
  }
  console.table(log.frames.map(f=>[f.file,Math.round(f.at-log.inputs[0].stamp),f.hash.slice(0,8),f.rail.slice(0,14),f.min,f.dark]))
  assert.deepEqual(log.requests,[])
  assert.deepEqual(log.errors,[])
  assert.ok(log.inputs.every(e=>e.trusted))
  assert.equal(log.inputs.length,actions.length)
  assert.ok(log.inputs[12].busy && log.inputs[12].commits===log.inputs[11].commits)
  assert.ok(log.initial.dark>500)
  assert.ok(log.frames.every(f=>f.rail===log.initial.rail),'Static rail changed')
  assert.equal(log.states.length,n)
  let a=false, b=false, c=false, i=false
  for (const [j,key] of [...actions].entries()) {
    if (key==='A') a=!a
    if (key==='B') b=!b
    if (key==='c') c=!c
    if (key==='i') i=!i
    const {text,labels}=log.states[initial+j+1]
    assert.ok(text.includes(a?'$1,111.11':'$1,250.00') && text.includes(b?'1,543':'1,234'))
    assert.ok(text.includes((+c + +i)+' of 10 selected'))
    assert.ok(labels.includes('Cover page, '+(c?'checked':'unchecked')))
    assert.ok(labels.includes('Table of contents, '+(i?'checked':'unchecked')))
    assert.ok(text.includes(key==='t'?'8,192':j>=12?'2,025':'25,210'))
  }
  const hashes=refs.map(r=>inspect(r).hash)
  assert.equal(hashes[0],hashes[8])
  assert.equal(hashes[2],hashes[6])
  let step=0, mark
  log.steps = [...actions].map((key,j) => ({key,down:log.inputs[j].stamp,commit:log.done[initial+j+1].at}))
  for (const [j,f] of log.frames.entries()) {
    const s=log.steps[step]
    if (f.hash===hashes[step]) {
      assert.ok(!mark,'Lost pending mark before result')
      f.state=step
      continue
    }
    assert.ok(s && f.at>=s.down-2,'Late or unsolicited paint')
    s.first ??= f.at-s.down
    if (f.hash===hashes[step+1]) {
      s.final=f.at-s.down
      s.file=f.file
      f.state=++step
      mark=undefined
    } else {
      mark ??= f.hash
      assert.equal(f.hash,mark)
      f.pending=s.key
      s.indicator ??= changes(refs[step],frames[j].bytes,targets.find(t=>t.key===s.key))
      assert.ok(s.indicator.count>0 && s.indicator.count<targets.find(t=>t.key===s.key).w*5)
    }
  }
  assert.equal(step,actions.length,'Missing intermediate presentation')
  assert.ok(log.steps[11].indicator, 'Long input had no visible feedback')
} finally {
  writeFileSync(dir+'/film.json',JSON.stringify(log,null,2))
  await browser.close()
}
