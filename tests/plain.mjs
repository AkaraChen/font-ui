// One text node. No custom element, DSL, form DOM or control styles.
import { chromium } from 'playwright'
import { readFileSync, mkdirSync } from 'node:fs'
import assert from 'node:assert/strict'
import { PNG } from 'pngjs'

const face = readFileSync('web/fonts/PortableUI.woff2').toString('base64')
const lines = [
  '\u2506Display\u2500name',
  '\u2510Ada\u2500Lovelace' + '\u2501'.repeat(12) + '\u2511',
  '\u2514A\u2504d\u2504a\u2503' + '\u2501'.repeat(12) + '\u2515',
  '\u2514A\u2534你\u0182\u2534好\u0182abc\u2503\u2501\u2515',
  '\u2516a@b' + '\u2501'.repeat(20) + '\u2517',
  '\u2507Enter\u2500a\u2500valid\u2500email',
  '\u2525Personal\u2502\u2524Team',
  '\u2521Send\u2500me\u2500updates',
  '\u251aOK\u251b\u2502\u251cSave\u2500changes\u251d',
]
mkdirSync('test-results', { recursive: true })
const browser = await chromium.launch()
try {
  const page = await browser.newPage()
  await page.setContent(
    `<style>@font-face{font-family:P;src:url(data:font/woff2;base64,${face})}body{white-space:pre;font:16px/normal P;color:#192335;font-feature-settings:"calt" 1;text-rendering:geometricPrecision}</style>${lines.join('\n')}`,
  )
  await page.evaluate(() => document.fonts.ready)
  for (const [size, pad] of [
    [16, 0],
    [16, 100],
    [24, 0],
  ]) {
    await page.setViewportSize({ width: Math.ceil(size * 19), height: Math.ceil(size * 30.5) })
    const rects = await page.evaluate(
      ({ size, pad }) => {
        const { body } = document
        body.style.fontVariationSettings = '"PADX" ' + pad
        body.style.fontSize = size + 'px'
        const node = body.firstChild
        let i = 0
        return node.data.split('\n').map((line) => {
          const range = new Range()
          range.setStart(node, i)
          range.setEnd(node, i + line.length)
          i += line.length + 1
          return range.getBoundingClientRect().toJSON()
        })
      },
      { size, pad },
    )
    const png = PNG.sync.read(
      await page.screenshot({ path: `test-results/plain-${size}-${pad}.png` }),
    )
    for (const [i, columns] of [
      [1, 24],
      [2, 15],
      [3, 9],
      [4, 23],
    ]) {
      const expected = (1.7 + 0.6 * columns + pad / 100) * size
      assert.ok(
        Math.abs(rects[i].width - expected) < 0.1,
        JSON.stringify({ i, expected, actual: rects[i] }),
      )
    }
    // A scan across the long button's upper padding must be uninterrupted blue.
    const { right, top } = rects[8]
    const y = Math.round(top + size * 0.8)
    for (let x = Math.floor(right - size * 7); x < right - size; ++x) {
      const p = 4 * (png.width * y + x)
      assert.ok(png.data[p + 2] > 200 && png.data[p] < 70, `button seam at ${x},${y}`)
    }
    console.log(`plain text · ${size}px PADX=${pad} · 24 cols ${rects[1].width}px`)
  }
} finally {
  await browser.close()
}
