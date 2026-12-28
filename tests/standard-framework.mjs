// Run byte-exact framework snapshots in the same single-Text renderer.
// These fixtures are optional because they live on a parallel Git branch.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'
import { audit, firstFrame, instrument } from './standard-dashboard-audit.mjs'
import { dashboardSite } from './standard-dashboard-site.mjs'

const tracks = '3bb5eb5966c6b4dcb6167a05bcf1e7e98aad64f8'
const selection = '32e72eda33cf917077d8dc97cf35550365fd898f'
const ranges = 'bb953c162139a496b1052aa16931f800165d624d'

function moduleSource(rev, name) {
  const blob = file => execFileSync('git', ['show', rev + ':standard/dashboard/lua/' + file])
  const line = blob('modules.txt').toString().split('\n').find(s => s.startsWith(name + ': '))
  const parts = line.trim().split(/\s+/).slice(1).map(path => blob(path + '.lua'))
  const source = parts.map(buf => buf.toString('utf8')).join('\n')
  assert.deepEqual(Buffer.from(source), Buffer.concat(parts.flatMap((buf, i) =>
    i ? [Buffer.from('\n'), buf] : [buf])))
  return source
}

const cases = [[tracks, 'dashboard', ['1070', '4'], 86]]
for (const rev of [selection, ranges]) {
  cases.push([rev, 'docs/sources', ['cieadbghjk', 'jhgbdaeic'], rev === ranges ? 34 : 130])
  cases.push([rev, 'docs/sources', ['cieadbghjk', 'kjhgbdaeic'], rev === ranges ? 35 : 144])
}
const dir = 'test-results/standard-dashboard/'
mkdirSync(dir, {recursive:true})
const url = await dashboardSite()
const browser = await chromium.launch({ args: ['--js-flags=--jitless'] })
const report = { version: browser.version(), requests: 0, cases: [] }
try {
  const page = await browser.newPage({viewport:{width:1367,height:851},deviceScaleFactor:1.25})
  await instrument(page)
  await page.goto(url)
  await firstFrame(page, 120000)
  await page.context().setOffline(true)
  page.on('request', () => report.requests++)
  for (const [rev, name, args, expected] of cases) {
    const source = moduleSource(rev, name)
    const probe = await page.evaluate(async ({source, args}) => {
      const port = performance.getEntriesByType('resource').find(e => e.name.includes('port.mjs?'))
      const {wire, measure, node} = await import(port.name)
      const committed = node.data
      try {
        measure(wire(source, args), 320)
        return probes.at(-1)
      } finally {
        node.data = committed
      }
    }, {source, args})
    report.cases.push({rev, name, probe})
    assert.equal(probe.source, source)
    assert.deepEqual(probe.args, args)
    assert.equal(probe.fuel, 27648)
    assert.equal(probe.prefix.length, 320)
    assert.equal(probe.marks.length, expected)
    assert.equal(probe.start, 129)
    assert.equal(probe.end, 130)
    assert.equal(probe.marks.at(-1), 0)
  }
  assert.equal(report.requests, 0)
  report.audit = await audit(page)
  console.log(report.version, report.cases.map(x => x.probe.marks.length))
} finally {
  writeFileSync(dir+'framework.json', JSON.stringify(report))
  await browser.close()
}
