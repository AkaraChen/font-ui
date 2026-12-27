import { chromium } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { dashboardSite } from './standard-dashboard-site.mjs'

const url = await dashboardSite(process.argv[2])
const dir = 'test-results/profile/' + (process.argv[3] || 'local')
mkdirSync(dir, { recursive: true })
const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const viewport = { width: 1440, height: 820 }
const samples = []
try {
  for (let i = 0; i < +(process.env.ROUNDS || 3); i++) {
    const page = await browser.newPage({ viewport })
    await page.addInitScript(() => {
      const read = Range.prototype.getBoundingClientRect
      let record, groups = {}
      let pointer, feedback
      const visible = fn => requestAnimationFrame(() => requestAnimationFrame(() => fn(performance.now())))
      addEventListener('pointerdown', e => {
        if (e.isTrusted) pointer = { down:performance.now(), stamp:e.timeStamp }
      }, true)
      addEventListener('click', e => {
        if (pointer && e.isTrusted) pointer.click = performance.now()
      }, true)
      new MutationObserver(() => {
        const main = document.querySelector('main')
        if (!pointer || feedback || !main?.hasAttribute('aria-busy')) return
        const sample = feedback = { busy:performance.now() }
        visible(t => {
          if (main.hasAttribute('aria-busy') && sample === feedback &&
              (sample.mark || +getComputedStyle(main).opacity < 1)) sample.visible = t
        })
      }).observe(document, { subtree:true, attributes:true, attributeFilter:['aria-busy'] })
      window.commits = []
      window.blocks = []
      new PerformanceObserver(list => blocks.push(...list.getEntries().map(e => [e.startTime,e.duration])))
        .observe({type:'longtask'})
      Range.prototype.getBoundingClientRect = function() {
        const first = !this.startOffset
        const t = performance.now()
        const rect = read.call(this)
        const ms = performance.now() - t
        if (first) {
          const s = this.startContainer.data
          const tag = s.startsWith('\u01b2') ? 'lua' :
            s.startsWith('\ue811') ? s.replace(/^[\ue811\ue814]+/, '').codePointAt(0) - 0xf9100 : 'advance'
          record = groups[tag] ??= {shapes:0, first:0, ranges:0, rest:0}
          record.shapes++
          record.first += ms
        } else record.rest += ms
        record.ranges++
        return rect
      }
      addEventListener('presentation', ({detail:d}) => {
        if (feedback && d.feedback) feedback.mark = d.feedback
        if (d.pending || d.repositioned) return
        window.frame = d
        const data = { commit:performance.now(), groups, error:d.error, route:d.route, length:d.length,
          captions:d.runs?.map(r => r.text) }
        if (pointer) data.input = { ...pointer, feedback }
        pointer = feedback = undefined
        commits.push(data)
        groups = {}
        visible(t => { data.visible = t })
      })
    })
    await page.goto(url)
    const result = []
    const sample = {result}
    samples.push(sample)
    let n=0
    for (const action of ['cold','t','w','t','w','A','c','i','2','4','r','r','ABA']) {
      const start = action === 'cold' ? 0 : await page.evaluate(() => performance.now())
      if (action === 'ABA') {
        await page.evaluate(() => {
          const main = document.querySelector('main')
          for (const k of 'ABA') {
            const t = frame.targets.find(t => t.key === k)
            main.dispatchEvent(new MouseEvent('click', {clientX:t.x+8,clientY:t.y+8-scrollY}))
          }
        })
      } else if (action !== 'cold') {
        for (const key of action) {
          const [x,y] = await page.evaluate(async k => {
            const target = () => frame.targets.find(t => t.key===k)
            const center = target().y + target().h/2
            if (center-scrollY < 0 || center-scrollY > innerHeight) {
              scrollTo(0,center-innerHeight/2)
              await new Promise(resolve => requestAnimationFrame(resolve))
            }
            const t=target()
            return [t.x+t.w/2,t.y+t.h/2-scrollY]
          },key)
          await page.mouse.click(x,y)
        }
      }
      n+=action==='cold'?1:action.length
      await page.waitForFunction(n => commits[n-1]?.visible || document.querySelector('.retry'),n,{timeout:150000})
      const data = await page.evaluate(n => commits[n-1],n)
      assert.ok(data && !data.error, data?.error || await page.locator('main').innerText())
      if (!start) {
        assert.ok(data.groups[16]?.shapes > 0, 'Missing contour measurements')
        sample.network = await page.evaluate(() => performance.getEntriesByType('resource').map(e =>
          [e.name.split('/').pop(), e.startTime,e.responseEnd,e.transferSize]))
        await page.context().setOffline(true)
      }
      if (action === 'ABA') {
        assert.ok(data.captions.includes('$1,111.11') && data.captions.includes('1,543'))
        sample.burst = await page.evaluate(() => commits.slice(-3))
      }
      if (action !== 'cold' && action !== 'ABA') {
        assert.ok(data.input?.click >= data.input?.down)
        data.firstFeedback = (data.input.feedback?.visible ?? data.visible) - data.input.stamp
        data.pointerToVisible = data.visible - data.input.stamp
      }
      const elapsed = Math.round(data.visible-start)
      result.push({action,start,...data,elapsed})
      if(!i && ['cold','t','w','i','2','4'].includes(action))
        await page.screenshot({path:dir+'/'+n+'-'+action+'.png',fullPage:true})
      console.log(i,action,elapsed)
      sample.blocks=await page.evaluate(() => blocks)
      writeFileSync(dir+'/profile.json',JSON.stringify({version:browser.version(),viewport,url,samples}, null, 2))
    }
    await page.close()
  }
} finally { await browser.close() }
