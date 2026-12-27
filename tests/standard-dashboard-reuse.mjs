// Count calls in the actual served modules. No source rewriting or injected caches.
import { chromium } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { dashboardSite } from './standard-dashboard-site.mjs'
import { instrument, audit } from './standard-dashboard-audit.mjs'

const url = await dashboardSite(process.argv[2])
const dir = process.env.SHOTS || 'test-results/standard-dashboard'
mkdirSync(dir, {recursive:true})
const browser = await chromium.launch({ args:['--js-flags=--jitless'] })
const page = await browser.newPage({ viewport:{width:1440,height:820} })
const cdp = await page.context().newCDPSession(page)
const report = { url,version:browser.version(),calls:[] }
try {
  await instrument(page)
  await cdp.send('Profiler.enable')
  await cdp.send('Profiler.startPreciseCoverage', { callCount:true,detailed:false })
  await page.goto(url)
  const actions = ['cold',...'ABciciABtwtwci']
  for (const [i,key] of actions.entries()) {
    if (i) {
      const [x,y] = await page.evaluate(k => {
        const t = displayed.targets.find(t => t.key === k)
        return [t.x+t.w/2,t.y+t.h/2-scrollY]
      },key)
      await page.mouse.click(x,y)
    }
    await page.waitForFunction(n => seen.length > n,i,{timeout:120000})
    if (!i) {
      await page.context().setOffline(true)
      await page.evaluate(() => scrollTo(0,65))
    }
    const calls = {key}
    const {result} = await cdp.send('Profiler.takePreciseCoverage')
    for (const script of result) {
      if (!script.url.startsWith(url)) continue
      for (const {functionName:name,ranges} of script.functions) {
        if (['open','place','visit','plot','glyph','measureText','layout','restore','readSource'].includes(name))
          calls[name] = (calls[name] || 0) + ranges[0].count
      }
    }
    report.calls.push(calls)
  }
  report.audit = await audit(page)
  console.table(report.calls)
  assert.ok(report.calls[0].plot && report.calls[0].glyph)
  for (const {key,plot=0,glyph=0} of report.calls.slice(1)) {
    if ('tw'.includes(key)) assert.ok(plot && glyph)
    else {
      assert.equal(plot,0,key)
      assert.ok(glyph < report.calls[0].glyph/2,key)
    }
  }
} finally {
  writeFileSync(dir+'/reuse.json',JSON.stringify(report,null,2))
  await browser.close()
}
