import { chromium, firefox } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { dashboardSite } from './standard-dashboard-site.mjs'

const url = await dashboardSite(process.argv[2])
const dir = 'test-results/profile/' + (process.argv[3] || 'local')
mkdirSync(dir, { recursive: true })
const engine = process.env.ENGINE || 'chromium'
const reflow = process.env.REFLOW === '1'
const browser = await ({ chromium, firefox })[engine].launch({
  args: engine === 'chromium' ? ['--js-flags=--jitless'] : [],
  ignoreDefaultArgs: reflow ? ['--hide-scrollbars'] : []
})
const touch = process.env.TOUCH === '1'
const viewport = touch ? {width:390,height:844} : {width:1440,height:820}
const device = touch ? {hasTouch:true, deviceScaleFactor:2, isMobile:true} : {}
const samples = []
try {
  for (let i = 0; i < +(process.env.ROUNDS || 3); i++) {
    const page = await browser.newPage({ viewport, ...device })
    await page.addInitScript(() => {
      const read = Range.prototype.getBoundingClientRect
      let record, groups = {}, calls = []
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
      window.longTasks = PerformanceObserver.supportedEntryTypes.includes('longtask')
      if (longTasks) new PerformanceObserver(list => blocks.push(...list.getEntries().map(e => [e.startTime,e.duration])))
        .observe({type:'longtask'})
      window.stages = []
      Range.prototype.getBoundingClientRect = function() {
        const first = !this.startOffset
        const t = performance.now()
        const rect = read.call(this)
        const ms = performance.now() - t
        if (first) {
          const s = this.startContainer.data
          const tag = s.startsWith('\u01b2') ? 'lua' :
            s.startsWith('\ue811') ? s.replace(/^[\ue811\ue814]+/, '').codePointAt(0) - 0xf9100 : 'advance'
          const call = {tag, at:t, chars:s.length, first:ms, rest:0, ranges:1}
          if (tag==='lua') {
            const end = s.search(/[\u0100\u01b4]/)
            call.args = s[end]==='\u01b4'
            call.source = s.slice(0,end).replace(/^[\u01b2\u01b3]+/,'')
              .replace(/[\u01a0-\u01a4]/g, c => '\n\r\t\v\f'[c.charCodeAt(0)-0x1a0])
          }
          calls.push(call)
          record = groups[tag] ??= {shapes:0, first:0, ranges:0, rest:0}
          record.shapes++
          record.first += ms
        } else {
          record.rest += ms
          calls.at(-1).rest += ms
          calls.at(-1).ranges++
        }
        record.ranges++
        return rect
      }
      addEventListener('presentation', ({detail:d}) => {
        if (d.pending && !d.message?.includes('KiB')) stages.push([performance.now(),d.message])
        if (feedback && d.feedback) feedback.mark = d.feedback
        if (d.pending || d.repositioned) return
        window.frame = d
        const data = { commit:performance.now(), groups, calls, error:d.error, route:d.route, length:d.length, width:d.width,
          captions:d.runs?.map(r => r.text) }
        if (pointer) data.input = { ...pointer, feedback }
        pointer = feedback = undefined
        commits.push(data)
        groups = {}
        calls = []
        visible(t => { data.visible = t })
      })
    })
    await page.goto(url)
    const result = []
    const sample = {result}
    samples.push(sample)
    let n=0
    // Revisit both sides of each toggle so that hot samples include
    // genuinely cached transitions. The burst still starts with A on.
    const actions = touch ? ['cold','A'] :
      reflow ? ['cold',1370,1315,1440,1370,1315,1440] :
      ['cold','t','w','t','w','A','c','i','2','4','r','r',...'AicAciAicAci','ABA']
    for (const action of actions) {
      const start = action === 'cold' ? 0 : await page.evaluate(() => performance.now())
      if (typeof action === 'number') {
        await page.setViewportSize({...viewport,width:action})
      } else if (action === 'ABA') {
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
          if (touch) await page.touchscreen.tap(x,y)
          else await page.mouse.click(x,y)
        }
      }
      n+=action==='ABA'?3:1
      await page.waitForFunction(n => commits[n-1]?.visible || document.querySelector('.retry'),n,{timeout:150000})
      const data = await page.evaluate(n => commits[n-1],n)
      assert.ok(data && !data.error, data?.error || await page.locator('main').innerText())
      if (!start) {
        Object.assign(sample,await page.evaluate(()=>({stages,longTasks})))
        assert.ok(data.groups[16]?.shapes > 0, 'Missing contour measurements')
        sample.network = await page.evaluate(() => performance.getEntriesByType('resource').map(e =>
          [e.name.split('/').pop(), e.startTime,e.responseEnd,e.transferSize]))
        await page.context().setOffline(true)
      }
      if (action==='A' || action==='c' || action==='i') {
        const pressed = result.filter(s=>s.action===action).length % 2 === 0
        if (action==='A') assert.ok(data.captions.includes(pressed?'$1,111.11':'$1,250.00'))
        else {
          const label = action==='c'?'Cover page':'Table of contents'
          const actual = await page.evaluate(k=>frame.targets.find(t=>t.key===k).label,action)
          assert.equal(actual,label+(pressed?', checked':', unchecked'))
        }
      }
      if (action==='t' || action==='w')
        assert.ok(data.captions.includes(action==='t'?'8,192':'2,025'))
      if (action === 'ABA') {
        sample.burst = await page.evaluate(() => commits.slice(-3))
        for (const [j,step] of sample.burst.entries()) {
          assert.ok(!step.error)
          assert.ok(step.captions.includes(j===2?'$1,111.11':'$1,250.00'))
          assert.ok(step.captions.includes(j===0?'1,234':'1,543'))
        }
      }
      if (reflow) {
        assert.equal(data.width,await page.evaluate(()=>document.documentElement.clientWidth))
        assert.ok(data.captions.includes('$1,250.00') && data.captions.includes('25,210'))
      } else if (action !== 'cold' && action !== 'ABA') {
        assert.ok(data.input?.click >= data.input?.down)
        data.firstFeedback = (data.input.feedback?.visible ?? data.visible) - data.input.stamp
        data.pointerToVisible = data.visible - data.input.stamp
      }
      const elapsed = Math.round(data.visible-start)
      result.push({action,start,...data,elapsed})
      if(!i && (touch || reflow || ['cold','t','w','i','2','4'].includes(action)))
        await page.screenshot({path:dir+'/'+n+'-'+action+'.png',fullPage:true})
      console.log(i,action,elapsed)
      sample.blocks=await page.evaluate(() => blocks)
      writeFileSync(dir+'/profile.json',JSON.stringify({engine,version:browser.version(),viewport,device,url,samples}, null, 2))
    }
    await page.close()
  }
} finally { await browser.close() }
