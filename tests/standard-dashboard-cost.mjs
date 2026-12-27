// Pass the same options and one URL per build. Count actual response
// bodies after versioning, including inline boot and transitive scripts.
import { chromium } from 'playwright'
import { writeFileSync, mkdirSync } from 'node:fs'
import assert from 'node:assert/strict'
import { dashboardSite } from './standard-dashboard-site.mjs'

const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const dir = 'test-results/standard-dashboard/cost'
mkdirSync(dir, { recursive: true })
const viewport = { width: 1440, height: 820 }
const keys = 'ABAtnw'
try {
  const sources = process.argv.slice(2)
  if (!sources.length) sources.push(await dashboardSite())
  for (const [i, url] of sources.entries()) {
    const report = { version: browser.version(), viewport, keys, files: {}, samples: [] }
    for (let j = 0; j < 3; j++) {
      const page = await browser.newPage({ viewport })
      await page.addInitScript(() => {
        window.events = []
        addEventListener('presentation', ({ detail: d }) => {
          if (!d.pending && !d.repositioned) events.push({ ...d, at: performance.now() })
        })
      })
      const responses = []
      // The shared language face can exceed Playwright's default
      // per-response inspector cache. Count the original binary once.
      const session = await page.context().newCDPSession(page)
      let fontId
      if (!j) {
        await session.send('Network.enable', {
          maxResourceBufferSize: 64*1024*1024, maxTotalBufferSize: 96*1024*1024
        })
        session.on('Network.responseReceived', ({response,requestId}) => {
          if (new URL(response.url).pathname.endsWith('/Standard.ttf')) fontId=requestId
        })
      }
      page.on('response', (r) => responses.push(r))
      await page.goto(url)
      await page.waitForFunction(() => events.length || document.querySelector('.retry'), null, {
        timeout: 120000
      })
      assert.ok(await page.evaluate(() => events[0]?.targets.length))
      if (!j) {
        for (const r of responses) {
          const type = r.request().resourceType()
          const name = new URL(r.url()).pathname.split('/').pop()
          if (name === 'Standard.ttf') {
            const result = await session.send('Network.getResponseBody',{requestId:fontId})
            assert.ok(result.base64Encoded)
            report.font = Buffer.byteLength(result.body, 'base64')
            continue
          }
          if (!['document', 'script'].includes(type)) continue
          const body = await r.body()
          const code =
            type === 'script'
              ? body.toString()
              : [...body.toString().matchAll(/<script[^>]*>([\s\S]*?)<\/script>/gi)]
                  .map((m) => m[1].replace(/^\n/, ''))
                  .join('')
          const lines = code.replace(/\n$/, '').split('\n')
          report.files[name || 'inline'] = {
            bytes: Buffer.byteLength(code),
            lines: lines.length,
            active: lines.filter((line) => line.trim() && !line.trimStart().startsWith('//')).length
          }
        }
        await page.screenshot({ path: dir + '/' + i + '.png' })
      }
      const row = [await page.evaluate(() => events[0].at)]
      for (const key of keys) {
        const [x, y, t, n] = await page.evaluate((k) => {
          const a = events.at(-1).targets.find((t) => t.key === k)
          return [a.x + a.w / 2, a.y + a.h / 2, performance.now(), events.length]
        }, key)
        await page.mouse.click(x, y)
        await page.waitForFunction((n) => events.length > n, n)
        row.push(await page.evaluate((t) => events.at(-1).at - t, t))
      }
      console.log(i, row.map(Math.round))
      report.samples.push(row)
      await page.close()
    }
    const files = Object.values(report.files)
    report.total = Object.fromEntries(
      ['lines', 'active', 'bytes'].map((k) => [k, files.reduce((s, f) => s + f[k], 0)])
    )
    report.medians = report.samples[0].map((_, k) => report.samples.map((s) => s[k]).sort((a, b) => a - b)[1])
    writeFileSync(dir + '/' + i + '.json', JSON.stringify(report, null, 2))
  }
} finally {
  await browser.close()
}
