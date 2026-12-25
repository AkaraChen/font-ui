import { readFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'

// The computed CSS family alone cannot exclude fallback. Ask Chromium which
// platform font actually produced the text run in this shadow node.
async function renderedFonts(cdp, selector) {
  const { result } = await cdp.send('Runtime.evaluate', {
    expression: `document.querySelector('font-ui').shadowRoot.querySelector(${JSON.stringify(selector)})`,
  })
  const { nodeId } = await cdp.send('DOM.requestNode', { objectId: result.objectId })
  return (await cdp.send('CSS.getPlatformFontsForNode', { nodeId })).fonts
}

test('the browser loads the committed font and only ss01 changes both marks', async ({ page }) => {
  const response = page.waitForResponse('**/src/fonts/controls.woff2')
  await page.goto('/')
  await page.evaluate(() => document.fonts.ready)
  const file = await readFile(new URL('../src/fonts/controls.woff2', import.meta.url))
  expect((await (await response).body()).equals(file)).toBe(true)
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('DOM.enable')
  await cdp.send('CSS.enable')
  await cdp.send('DOM.getDocument', { depth: -1, pierce: true })

  for (const [selector, codepoint] of [['input[name=frac]', 0xE000], ['input[value="700"]', 0xE001]]) {
    const input = page.locator(selector)
    const mark = selector + ' + .glyph'
    const glyph = page.locator(mark)
    const checkFont = async () => {
      expect(await renderedFonts(cdp, mark)).toEqual([
        expect.objectContaining({ familyName: 'Font UI Controls', isCustomFont: true, glyphCount: 1 }),
      ])
      expect(await glyph.textContent()).toBe(String.fromCodePoint(codepoint))
    }
    await checkFont()
    await expect(input).not.toBeChecked()
    await expect(glyph).toHaveCSS('font-feature-settings', '"ss01" 0')
    const off = await glyph.screenshot()
    await input.click()
    await checkFont()
    await expect(input).toBeChecked()
    await expect(glyph).toHaveCSS('font-feature-settings', '"ss01"')
    const on = await glyph.screenshot()
    expect(on.equals(off)).toBe(false)

    // Negative control: leave native state and DSL selected. Disable only
    // the feature. The pixels must return to the exact original mark.
    await glyph.evaluate(el => { el.style.fontFeatureSettings = '"ss01" 0' })
    expect((await glyph.screenshot()).equals(off)).toBe(true)
    await expect(input).toBeChecked()
    await glyph.evaluate(el => { el.style.fontFeatureSettings = '"ss01" 1' })
    expect((await glyph.screenshot()).equals(on)).toBe(true)
  }
})

test('the DSL controls real variable outlines and GPOS advances', async ({ page }) => {
  await page.goto('/')
  const ui = page.locator('font-ui')
  const render = (weight, sign) => ui.evaluate((el, [w, s]) => {
    el.dsl = `<form><checkbox name="x" axes="wght=${w}">X</checkbox>
      <button>Go <glyph name="arrow" features="${s}palt"/></button></form>`
  }, [weight, sign])
  const box = ui.locator('.choice .glyph')
  const arrow = ui.locator('button .glyph')
  await render(400, '-')
  await page.evaluate(() => document.fonts.ready)
  const thin = await box.screenshot()
  const width = (await arrow.boundingBox()).width
  await render(700, '+')
  expect((await box.screenshot()).equals(thin)).toBe(false)
  expect((await arrow.boundingBox()).width).toBeLessThan(width)
})
