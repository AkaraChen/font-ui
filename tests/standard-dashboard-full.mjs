// Exercise the complete public program, from network Lua to native input.
// Record progress from the same unmodified Range used by the app so an
// interrupted run still identifies the last module and cell it reached.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, writeFileSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { webkit, chromium, firefox } from 'playwright'
import { instrument, audit } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const engine = process.env.ENGINE || 'webkit'
const dir = process.env.SHOTS || 'test-results/full-' + engine
mkdirSync(dir, {recursive:true})
const url = await dashboardSite(process.argv[2])
const browser = await ({webkit, chromium, firefox})[engine].launch({
  executablePath:engine === 'webkit' ? process.env.WK : undefined,
  args:engine === 'chromium' ? ['--js-flags=--jitless'] : []
})
const page = await browser.newPage({viewport:{width:1440,height:820}})
page.setDefaultTimeout(600000)
const result = {url, engine, version:browser.version(), progress:[], frames:[], errors:[], offline:[]}
const save = () => writeFileSync(dir+'/report.json',JSON.stringify(result))
const hash = data => createHash('sha256').update(data).digest('hex')
const entry = m => { result.progress.push(m); console.log(JSON.stringify(m)); save() }
let watchdog
function reset() {
  clearTimeout(watchdog)
  watchdog = setTimeout(() => {
    result.errors.push('No progress for ten minutes')
    save()
    browser.close()
  }, 600000)
}
await page.addInitScript(() => Object.defineProperty(window,'WebAssembly',{value:undefined,configurable:true}))
await instrument(page)
await page.addInitScript(() => {
  const read = Range.prototype.getBoundingClientRect
  let last = 0, index
  function report(step,offset) {
    last = performance.now()
    console.log('Progress '+JSON.stringify([Math.round(last),step,probes.length,queries.size,offset]))
  }
  Range.prototype.getBoundingClientRect = function() {
    const rect = read.call(this)
    if (performance.now()-last >= 15000) report('cell',this.startOffset)
    return rect
  }
  window.presses = []
  addEventListener('click', e => presses.push([e.isTrusted,e.clientX,e.clientY,scrollY]),true)
  addEventListener('presentation', ({detail:d}) => {
    const step = d.message?.match(/(\d+) \/ 98 modules/)?.[1]
    if (step !== index || !d.pending) report(d.error || (d.pending ? step || 'layout' : d.feedback || d.route))
    index = step
  })
})
page.on('pageerror', e => { result.errors.push(e.message); save() })
page.on('crash', () => { result.errors.push('crash'); save() })
page.on('console', m => {
  if (m.text().startsWith('Progress ')) {
    reset()
    entry(JSON.parse(m.text().slice(9)))
  }
})
async function settle() {
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}
async function capture(name) {
  await settle()
  const {f,text,info} = await page.evaluate(() => {
    const main=document.querySelector('main'),css=getComputedStyle(main)
    const text=main.firstChild.data
    // Every absolute placement has zero advance. A split ligature can
    // push all later glyphs right even if the labels and hits still agree.
    let advance
    if (!text.includes('\n')) {
      const range=new Range()
      range.selectNodeContents(main.firstChild)
      advance=Array.from(range.getClientRects(),r=>r.width).reduce((a,b)=>a+b,0)
    }
    return {f:displayed,text, info:{advance,features:css.fontFeatureSettings,scroll:scrollY,indent:parseFloat(css.textIndent),
      pitch:parseFloat(css.lineHeight),height:parseFloat(css.height),top:main.getBoundingClientRect().top,
      errors:seen.filter(x=>x.error), index:seen.length, presses:[...presses]}}
  })
  const image = await page.screenshot({path:dir+'/'+name+'.png'})
  const frame={name,...info,f,sha256:hash(image),display:hash(text),audit:await audit(page)}
  result.frames.push(frame)
  save()
  writeFileSync(dir+'/'+name+'.txt.gz',gzipSync(text))
  console.log(name, f.route, f.targets.length, info.scroll,frame.sha256)
  if (!text.includes('\n')) assert.equal(info.advance,0,name+' advanced the text cursor')
  return frame
}
async function commit(name,n) {
  await page.waitForFunction(n => seen.length>n || document.querySelector('.retry'),n,{timeout:0})
  const error = await page.evaluate(()=>document.querySelector('.retry')?.textContent || seen.at(-1)?.error)
  if (error) {
    await page.screenshot({path:dir+'/error.png'})
    const last = await page.evaluate(()=>({probe:probes.at(-1),query:[...queries.values()].at(-1)}))
    writeFileSync(dir+'/last-input.json',JSON.stringify(last))
    throw Error(error)
  }
  return capture(name)
}
async function scroll(name, y) {
  await page.evaluate(y=>scrollTo(0,y),y)
  return capture(name)
}
async function click(before,key,name) {
  const t = before.f.targets.find(t=>t.key===key)
  assert.ok(t,key+' missing')
  const x = t.x+t.w/2, y = t.y+t.h/2-before.scroll
  assert.ok(y>=0 && y<820, key+' outside viewport '+y)
  await page.mouse.click(x,y)
  const next = await commit(name,before.index)
  assert.equal(next.index,before.index+1)
  assert.ok(next.presses.at(-1)?.[0])
  return next
}
try {
  reset()
  // Hold only the large font request until the inspector has copied the
  // actual source. A 60 MB response can evict even a small earlier body.
  const sourceRead = Promise.withResolvers()
  await page.route('**/Standard.ttf*', async route => {
    await sourceRead.promise
    await route.continue()
  }, { times:1 })
  const raw = page.waitForResponse(r=>r.url().includes('/app.txt'))
  const face = page.waitForResponse(r=>r.url().includes('/Standard.ttf'))
  await page.goto(url,{waitUntil:'domcontentloaded'})
  const source = await (await raw).text()
  sourceRead.resolve()
  result.modules = source.split('\x1e').length
  assert.equal(result.modules,98)
  result.source = hash(source)
  result.fontURL = (await face).url()
  // The WebKit inspector evicts responses this large. Download a reference
  // copy in Node for the independent replay. Nothing is sent to the page.
  const reference = await fetch(result.fontURL)
  assert.ok(reference.ok)
  result.ttf = hash(Buffer.from(await reference.arrayBuffer()))
  save()
  const home = await commit('home',0)
  await page.context().setOffline(true)
  page.on('request', r=>result.offline.push(r.url()))
  const month = await click(home,'t','month')
  const week = await click(month,'w','week')
  const table = await scroll('table',900)
  const first = await click(table,'c','first')
  const second = await click(first,'i','second')
  const saved = await scroll('saved',0)
  const graph = await click(saved,'2','analytics')
  const team = await click(graph,'4','team')
  const back = await click(team,'r','back')
  const restored = await click(back,'r','restored')
  await scroll('selected',900)
  const trace = await page.evaluate(()=>({probes,queries:[...queries.values()],advances:Object.fromEntries(widths)}))
  writeFileSync(dir+'/native.json',JSON.stringify(trace))
  for (const [view,key] of [[home,'n'],[month,'t'],[week,'w']])
    assert.ok(view.f.targets.some(t=>t.key===key && t.label.includes('selected')))
  assert.deepEqual([home,graph,team,back,restored].map(s=>s.f.route),['0','20','420','20','0'])
  assert.deepEqual(restored.f.targets.map(t=>t.label),saved.f.targets.map(t=>t.label))
  assert.equal(restored.display,saved.display)
  assert.equal(restored.sha256,saved.sha256)
  assert.ok(table.scroll > 0)
  assert.ok(second.f.runs.map(r=>r.text).join('').includes('2 of 10 selected'))
  assert.ok(restored.f.targets.some(t=>t.key==='w' && t.label.includes('selected')))
  assert.deepEqual(result.errors,[])
  assert.deepEqual(result.offline,[])
  result.complete = true
} catch (error) {
  result.errors.push(error.message)
  throw error
} finally {
  clearTimeout(watchdog)
  save()
  await browser.close()
}
