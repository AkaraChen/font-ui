import { readFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'

const dsl = page => page.locator('font-ui').evaluate(ui => ui.dsl)

test.beforeEach(async ({ page }) => {
  await page.goto('/')
  await page.evaluate(() => document.fonts.ready)
})

test('external JS writes the new DSL, and both native form data and rendering follow it', async ({ page }) => {
  await page.locator('font-ui').evaluate(ui => {
    const property = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(ui), 'dsl')
    window.writes = []
    Object.defineProperty(ui, 'dsl', {
      get: property.get,
      set(source) { window.writes.push(source); property.set.call(this, source) },
    })
    ui.addEventListener('ui-submit', event => { window.submitted = Object.fromEntries(event.detail) })
  })
  const field = page.getByRole('textbox', { name: 'Sample text' })
  const submit = page.getByRole('button', { name: 'Submit sample' })
  await field.fill('')
  await submit.click()
  await expect(page.getByRole('alert')).toContainText('Enter sample text.')
  await expect(field).toHaveAccessibleDescription('Enter sample text.')
  await expect(field).toHaveAttribute('aria-invalid', 'true')
  expect(await dsl(page)).toContain('<error for="text">')
  const value = 'A&V "<input/>" 1/2'
  await field.fill(value)
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.locator('.sample')).toHaveText(value)
  await expect(page.getByRole('textbox')).toHaveCount(1)
  await page.getByRole('radio', { name: 'Bold' }).click()
  await page.getByRole('checkbox', { name: 'Fractions' }).click()
  await expect(page.locator('.sample')).toHaveCSS('font-variation-settings', /"wght" 700/)
  await expect(page.locator('.sample')).toHaveCSS('font-feature-settings', /"frac"(?! 0)/)
  await submit.click()
  const source = await dsl(page)
  expect(source).toContain('value="A&amp;V &quot;&lt;input/&gt;&quot; 1/2"')
  expect(source).toContain('<status>Submitted locally · 1</status>')
  expect(await page.locator('pre code').textContent()).toBe(source)
  await expect(page.getByRole('status')).toContainText('Submitted locally · 1')
  const { writes, submitted } = await page.evaluate(() => ({ writes: window.writes, submitted: window.submitted }))
  expect(writes).toHaveLength(6)
  expect(writes[4]).toContain('name="frac" features="+ss01"')
  expect(writes.at(-1)).toBe(source)
  expect(submitted).toEqual({ text: value, weight: '700', kern: 'on', frac: 'on' })
  await page.getByRole('button', { name: 'Reset' }).click()
  await expect(field).toHaveValue('AV 1/2')
  await expect(page.getByRole('status')).toHaveCount(0)
  await expect(page.getByRole('radio', { name: 'Regular' })).toBeChecked()
  await expect(page.getByRole('checkbox', { name: 'Fractions' })).not.toBeChecked()
})

test('keyboard edits retain focus and the insertion point across renders', async ({ page }) => {
  const field = page.getByRole('textbox')
  await page.locator('label[for=text]').click()
  await expect(field).toBeFocused()
  await field.press('Home')
  await field.press('ArrowRight')
  await page.keyboard.type('BC')
  await expect(field).toHaveValue('ABCV 1/2')
  expect(await field.evaluate(el => el.selectionStart)).toBe(3)
  await page.keyboard.press('Tab')
  await page.keyboard.press('ArrowRight')
  const bold = page.getByRole('radio', { name: 'Bold' })
  await expect(bold).toBeFocused()
  await expect(bold).toBeChecked()
  await page.keyboard.press('ArrowLeft')
  await expect(bold).not.toBeChecked()
  await page.keyboard.press('Tab')
  await page.keyboard.press('Space')
  await expect(page.getByRole('checkbox', { name: 'Kerning' })).not.toBeChecked()
  expect(await dsl(page)).toContain('features="-kern -frac"')
  await field.press('Enter')
  await expect(page.getByRole('status')).toContainText('Submitted locally · 1')
})

test('a standalone component accepts only DSL and rejects malformed trees atomically', async ({ page }) => {
  const source = '<form><checkbox name="ok">Accept</checkbox></form>'
  await page.evaluate(source => {
    const ui = document.createElement('font-ui')
    ui.id = 'alone'
    document.body.append(ui)
    ui.dsl = source
  }, source)
  const ui = page.locator('#alone')
  const box = ui.getByRole('checkbox')
  await box.click()
  await expect(box).not.toBeChecked()
  await ui.evaluate(el => { el.dsl = el.dsl.replace('name="ok"', 'name="ok" features="+ss01"') })
  await expect(box).toBeChecked()
  const rejected = await ui.evaluate(el => {
    const last = el.dsl
    const invalid = [
      '<form>', '<form><script/></form>', '<form onclick="foo()"/>',
      '<form><checkbox name="x" features="+kern"/></form>',
      '<form><input name="x" axes="wght=1000"/></form>',
      '<form><label for="x">Missing</label></form>',
      '<form><group name="x" label="X"><radio value="a" features="+ss01">A</radio><radio value="b" features="+ss01">B</radio></group></form>',
    ]
    return invalid.every(source => {
      try { el.dsl = source; return false }
      catch (error) { return error instanceof SyntaxError && el.dsl === last }
    })
  })
  expect(rejected).toBe(true)
  await expect(box).toBeChecked()
})

test('the documented form renders as written', async ({ page }) => {
  const spec = await readFile(new URL('../docs/dsl.md', import.meta.url), 'utf8')
  const source = spec.match(/```xml\n(<form>[\s\S]*?<\/form>)/)[1]
  await page.locator('font-ui').evaluate((ui, value) => { ui.dsl = value }, source)
  await expect(page.getByRole('textbox')).toHaveValue('AV 1/2')
  await expect(page.getByRole('radio', { name: 'Regular' })).toBeChecked()
  await expect(page.getByRole('checkbox', { name: 'Kerning' })).toBeChecked()
  await expect(page.getByRole('button', { name: 'Submit sample' })).toBeVisible()
})

test('long text does not widen the page', async ({ page }) => {
  await page.getByRole('textbox').fill('W'.repeat(90))
  for (const width of [390, 900, 1280]) {
    await page.setViewportSize({ width, height: 800 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  }
})
