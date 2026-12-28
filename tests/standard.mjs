// Test the real static page, including its initial fetch and offline paste.
// Use an optional published URL to audit the exact same deployment.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { observeFont } from './standard-font-response.mjs'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'

const dir = 'test-results/standard/'
const read = file => JSON.parse(readFileSync(dir + file))
const cases = Object.fromEntries(read('cases.json').map(c => [c.name, c]))
const placements = read('placements.json')
const files = ['index.html', 'app.mjs', 'worker.mjs', 'layout.mjs', 'decode.mjs', 'Standard.ttf', 'app.lua']
const hash = bytes => createHash('sha256').update(bytes).digest('hex')
const disk = file => readFileSync('dist/standard/' + file)
const server = createServer((req, res) => {
  const name = req.url.slice(1) || 'index.html'
  if (!files.includes(name)) return res.writeHead(404).end()
  res.setHeader('content-type', name.endsWith('.mjs') ? 'text/javascript' :
    name.endsWith('html') ? 'text/html' : name.endsWith('.ttf') ? 'font/ttf' : 'text/plain')
  res.end(disk(name))
})
if (!process.argv[2]) await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
const url = process.argv[2] || 'http://127.0.0.1:' + server.address().port + '/'
const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const viewport = { width: 390, height: 844 }
const context = await browser.newContext({ viewport, isMobile: true, hasTouch: true, deviceScaleFactor: 3 })
const page = await context.newPage()
const network = [], responses = [], failures = [], results = {}
const summary = { version: browser.version(), viewport, dpr: 3, url, network, results }
const save = () => writeFileSync(dir + 'browser.json', JSON.stringify(summary, null, 2))
const errors = []
page.on('pageerror', e => errors.push(e.message))
context.on('request', req => network.push(req.url()))
context.on('requestfailed', req => failures.push(req.url()))
context.on('response', r => responses.push(r))
await page.addInitScript(() => {
  window.received = []
  window.touches = []
  addEventListener('pointerdown', e => touches.push([e.pointerType, e.isTrusted]))
  window.Worker = class extends Worker {
    constructor(...args) {
      super(...args)
      this.addEventListener('message', ({ data: { bitmap, ...data } }) => {
        received.push({ ...data, pixels: bitmap && [bitmap.width, bitmap.height], at: performance.now() })
      })
    }
  }
})
async function settled(n, timeout = 30000) {
  await page.waitForFunction(count => received.length >= count, n, { timeout })
  return page.evaluate(() => new Promise(resolve => requestAnimationFrame(() =>
    requestAnimationFrame(() => resolve({ ...received.at(-1), now: performance.now() })))))
}
const count = () => page.evaluate(() => received.length)
const capture = async name => PNG.sync.read(await page.screenshot({path:dir + name + '.png'}))
const labels = frame => frame.targets.map(t => t.label)
const pixel = (png, x, y) => png.data.subarray(4*(y*png.width+x),4*(y*png.width+x)+3).toString('hex')
async function apply(name) {
  const before = await count()
  await page.evaluate(source => {
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', source)
    dispatchEvent(new ClipboardEvent('paste', { clipboardData }))
  }, cases[name].source)
  return settled(before+1)
}
async function tap(point) {
  const before = await count()
  const t = await page.evaluate(() => performance.now())
  await page.touchscreen.tap(...point)
  const frame = await settled(before+1)
  frame.toTwoFrames = Math.round(frame.now - t)
  frame.point = point
  return frame
}
function compare(name, trace) {
  const expected = cases[name].expected
  assert.deepEqual(trace.output.slice(0,expected.length), expected, name)
  assert.ok(trace.output.slice(expected.length).every(x=>x===0))
  const port = placements[name==='radius' ? '1-2' : name==='fill' ? '2-10' : '1-10']
  const rows = port.map(run => [run.at(-1)[2]/16,...run.filter(g=>g[1].startsWith('extent')).map(g=>Number(g[1].split('.')[1]))])
  assert.deepEqual(trace.ports, [...rows, ...rows], name)
  assert.deepEqual(trace.draw.filter(d=>d.cp>=0xe400).map(d=>d.cp-0xe000),
    trace.ports.filter(([cp])=>cp).map(([cp])=>cp))
}
try {
  const workerReady = page.waitForEvent('worker')
  const fontResponse = await observeFont(page, url + 'Standard.ttf', disk('Standard.ttf').length)
  await page.goto(url)
  const worker = await workerReady
  const initial = await settled(1)
  summary.wasm = [await page.evaluate(()=>typeof WebAssembly), await worker.evaluate(()=>typeof WebAssembly)]
  assert.deepEqual(summary.wasm,['undefined','undefined'])
  assert.deepEqual(initial.pixels,[1170,576])
  assert.equal(await page.locator('canvas').count(),1)
  assert.deepEqual(labels(initial),['Stars 0','Votes 0'])
  results.initial = initial
  summary.assets = {}
  for(const response of responses) {
    const file = response.url().slice(url.length) || 'index.html'
    assert.ok(files.includes(file),file)
    const bytes = file === 'Standard.ttf' ? await fontResponse() : await response.body()
    assert.equal(hash(bytes),hash(disk(file)),file)
    summary.assets[file] = { sha256:hash(bytes), bytes:bytes.length, status:response.status() }
  }
  assert.deepEqual(Object.keys(summary.assets).sort(),[...files].sort())
  assert.equal(summary.assets['Standard.ttf'].sha256,read('font.json').sha256)
  const onlineCount = network.length
  await context.setOffline(true)
  await capture('initial')
  // Observe the actual native calls. No replacement results, host VM or
  // test-only page. The first render above ran without any instrumentation.
  await worker.evaluate(() => {
    const p = OffscreenCanvasRenderingContext2D.prototype
    const measure = p.measureText, draw = p.fillText
    self.trace = { output:[], ports:[], draw:[] }
    p.measureText = function(text) {
      const m = measure.call(this,text)
      const cp = text.charCodeAt(0)
      const bounds = [m.actualBoundingBoxLeft,m.actualBoundingBoxAscent,
        m.actualBoundingBoxRight,m.actualBoundingBoxDescent].map(v=>Math.round(v)-1)
      if (text.includes('\u0100')) {
        const input = text.slice(0,text.indexOf('\u0100'))
        const suffix = text.slice(input.length+1,-8192)
        if (suffix.endsWith('\u0101')) self.trace = {output:[],ports:[],draw:[], input, events:suffix.slice(0,-1)}
        const bits = Math.round(m.width*16)-1
        trace.output.push(...bounds,bits>>14,(bits>>7)&127,bits&127)
      } else if (cp>=0xe500 && cp<0xe600) {
        trace.ports.push(m.width ? [m.width,...bounds] : [0])
      }
      return m
    }
    p.fillText = function(s,x,y) {
      const t=this.getTransform()
      trace.draw.push({cp:s.charCodeAt(0),text:[...s].map(g=>String.fromCharCode(g.charCodeAt(0)%128)).join(''),
        x:t.a*x+t.e, y:t.d*y+t.f, scale:[t.a,t.d]})
      return draw.call(this,s,x,y)
    }
  })
  const trace = () => worker.evaluate(()=>self.trace)
  // The actual page starts on the conditional program. Both instances
  // cross the threshold independently. Replay exactly the same touches
  // after changing only the Lua predicate, still offline.
  const points = [[24,55],[365,134],[320,82],[52,126]]
  assert.equal(cases['toggle-both'].source, disk('app.lua').toString())
  assert.equal(cases['toggle-changed'].source,
    cases['toggle-both'].source.replace('n == step','n == step * 2'))
  for (const [name, expected] of [
    ['toggle-both', [[1,0],[1,5],[0,5],[0,0]]],
    ['toggle-changed', [[1,0],[1,5],[2,5],[2,10]]],
  ]) {
    if (name==='toggle-changed') {
      assert.deepEqual(labels(await apply(name)),labels(initial))
    }
    results[name] = []
    for (const [i,point] of points.entries()) {
      const frame = await tap(point)
      const raw = await trace()
      const [a,b] = expected[i]
      assert.equal(raw.input.replaceAll('\u01a0','\n'),cases[name].source)
      assert.equal(raw.events,'ABAB'.slice(0,i+1))
      assert.deepEqual(labels(frame),['Stars '+a,'Votes '+b])
      assert.deepEqual(raw.draw.filter(g=>g.cp<0xe400).map(g=>g.text),['Stars',String(a),'Votes',String(b)])
      if (i===3) compare(name,raw)
      if (name==='toggle-both' && i===2) compare('toggle',raw)
      results[name].push({...frame,raw})
      await capture(name+'-'+raw.events)
    }
  }
  summary.touches = await page.evaluate(()=>touches)
  assert.deepEqual(summary.touches, Array(8).fill(['touch',true]))
  // Repeat #1337 with its byte-identical original source.
  assert.deepEqual(labels(await apply('original')),labels(initial))
  // Two misses ahead of a valid input act as a queue barrier.
  const baseline = await count()
  await page.touchscreen.tap(18,50)
  await page.touchscreen.tap(100,96)
  const first = await tap([24,55])
  assert.equal(await count(),baseline+1)
  assert.deepEqual(labels(first),['Stars 1','Votes 0'])
  results.A = first
  await capture('A')
  results.AB = await tap([365,134])
  assert.deepEqual(labels(results.AB),['Stars 1','Votes 5'])
  await capture('AB')
  const last = await tap([320,82])
  assert.deepEqual(labels(last),['Stars 2','Votes 5'])
  const raw = await trace()
  compare('original',raw)
  assert.equal(raw.events,'ABA')
  assert.equal(raw.input.replaceAll('\u01a0','\n'),cases.original.source)
  assert.deepEqual(raw.draw.filter(g=>g.cp<0xe400).map(g=>g.text),['Stars','2','Votes','5'])
  results.original = { ...last, raw }
  const main = await capture('original')
  assert.equal(pixel(main,90,90),'f0f0f1')
  assert.equal(pixel(main,64,64),'ffffff')
  const beforeBurst = await count()
  const start = Date.now()
  for (const key of 'ABA'.repeat(3)) await page.touchscreen.tap(150,key==='A'?46:130)
  // The worker serializes all nine shapes. Apply the same stall deadline
  // as a single tap to each response, keeping the total duration visible.
  for (let i=1; i<9; i++) {
    await page.waitForFunction(n => received.length >= n, beforeBurst+i, { timeout: 30000 })
  }
  results.burst = { ...await settled(beforeBurst+9), elapsed: Date.now()-start }
  const burst = await page.evaluate(n => received.slice(n).map(({ at, targets }) =>
    ({ at, labels: targets.map(t => t.label) })), beforeBurst)
  let a = 2, b = 5
  assert.deepEqual(burst.map(frame => frame.labels), [...'ABA'.repeat(3)].map(key => {
    if (key === 'A') a++
    else b += 5
    return ['Stars ' + a, 'Votes ' + b]
  }))
  results.burst.frames = burst
  assert.deepEqual(labels(results.burst),['Stars 8','Votes 20'])
  compare('burst',await trace())
  console.log('nine queued touches', results.burst.elapsed, 'ms')
  save()
  for(const name of ['rename','stride','swap','same','callback','parallel','equivalent','keys',
    'padding','radius','fill','fixed','wide-counter','long']) {
    let frame=await apply(name)
    assert.ok(frame.targets,name+' '+frame.error)
    for (const key of cases[name].events) {
      const target=frame.targets.find(t=>t.key===key)
      frame=await tap([target.x+30,target.y+20])
    }
    const raw = await trace()
    assert.equal(raw.events,cases[name].events)
    compare(name,raw)
    const png=await capture(name)
    if(name==='wide-counter') {
      assert.deepEqual(labels(frame),['Stars 2558','Votes 0'])
      assert.deepEqual(raw.draw.filter(g=>g.cp<0xe400).map(g=>g.text),['Stars','2558','Votes','0'])
    }
    if(name==='fill') assert.equal(pixel(png,90,90),'fafafa')
    if(name==='radius') assert.equal(pixel(png,64,64),'f0f0f1')
    if(name==='padding') assert.equal(frame.targets[0].h,54)
    if(name==='fixed') assert.ok(raw.draw.filter(d=>d.cp<0xe400)[1].x<500)
    results[name]={...frame,raw}
  }
  await worker.evaluate(()=>{trace.draw=[];trace.ports=[]})
  const wide = await count()
  await page.setViewportSize({width:150,height:844})
  const narrow = await settled(wide+1)
  assert.equal(narrow.pixels[0],450)
  assert.ok(narrow.targets[0].h>70)
  assert.deepEqual(labels(narrow),labels(results.long))
  results.narrow = {...narrow,raw:await trace()}
  compare('long',results.narrow.raw)
  await capture('narrow')
  assert.deepEqual(labels(await tap([80,narrow.targets[1].y+10])),['Constellations 2','Votes 10'])
  for(const name of ['duplicate','truncated','bad-call','wrong-handler']) {
    const bad=await apply(name)
    assert.ok(bad.error && !bad.pixels, name)
    results[name]=bad
  }
  await apply('undefined')
  results.undefined=await tap([70,45])
  assert.ok(results.undefined.error)
  assert.equal(network.length,onlineCount)
  assert.deepEqual(failures,[])
  assert.deepEqual(errors,[])
  summary.offlineRequests=network.length-onlineCount
  // Separate font-deletion control, loaded locally into the same worker.
  summary.noGSUB = await worker.evaluate(async ([data,src])=>{
    const f=new FontFace('Control',Uint8Array.from(atob(data),c=>c.charCodeAt(0)))
    self.fonts.add(await f.load())
    const c=new OffscreenCanvas(2,2).getContext('2d')
    c.font='64px Control'
    c.textRendering='geometricPrecision'
    return c.measureText(src+'\u0100ABA\u0101'+'\u01b0'.repeat(8192)).width
  },[readFileSync(dir+'no-GSUB.ttf','base64'),results['toggle-both'][2].raw.input])
  assert.equal(summary.noGSUB,0)
  console.log(summary.version,summary.wasm,summary.offlineRequests,'offline requests',
    labels(last),[first,results.AB,last].map(f=>f.toTwoFrames), 'ms', labels(results.burst))
} finally {
  save()
  await browser.close()
  server.close()
}
