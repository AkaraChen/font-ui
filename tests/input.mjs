import assert from 'node:assert/strict'

// Use the demo's actual event loop for the invalid XML and external focus cases.
export async function checkInput(page, hit, compare) {
  const ui = page.locator('font-ui')
  const key = (k) => page.keyboard.press(k)
  const state = (id) =>
    ui.evaluate(async (el, id) => {
      const { parse, compile } = await import('./codec.js')
      const form = parse(el.dsl)
      const proxy = el.querySelector('[data-id="' + id + '"]')
      return {
        active: document.activeElement.dataset.id,
        focus: form.getAttribute('focus'),
        selection: form.getAttribute('selection'),
        range: [proxy.selectionStart, proxy.selectionEnd],
        value: proxy.value,
        xml: form.querySelector('#' + id).getAttribute('value') || '',
        rendered: el.querySelector('.portable').textContent === compile(el.dsl).text,
      }
    }, id)
  async function expectEdit(id, value, start, end = start) {
    assert.deepEqual(await state(id), {
      active: id,
      focus: id,
      selection: start + ':' + end,
      range: [start, end],
      value,
      xml: value,
      rendered: true,
    })
  }
  await hit('name')
  await key('ControlOrMeta+a')
  await page.keyboard.insertText('Ada\u000bX')
  await expectEdit('name', 'AdaX', 4)
  await compare(await ui.evaluate((el) => el.dsl), 'sanitized')
  // Exercise an actual paste in the isolated headless browser as well as insertText.
  await key('ControlOrMeta+a')
  await ui.evaluate((el) => {
    el.addEventListener(
      'copy',
      (event) => {
        event.preventDefault()
        event.clipboardData.setData('text/plain', 'Ada\u000bX')
      },
      { once: true },
    )
    el.addEventListener(
      'paste',
      (event) => {
        window.pasted = event.clipboardData.getData('text/plain')
      },
      { once: true },
    )
  })
  await key('ControlOrMeta+c')
  await key('ControlOrMeta+v')
  assert.equal(await page.evaluate(() => window.pasted), 'Ada\u000bX')
  await expectEdit('name', 'AdaX', 4)
  await page.keyboard.type('Y')
  await expectEdit('name', 'AdaXY', 5)
  await key('Tab')
  await page.keyboard.insertText('ada@font.test')
  await key('Enter')
  assert.match(await page.locator('#message').textContent(), /已提交/)
  await expectEdit('email', 'ada@font.test', 13)

  // A no-op after filtering still has to repair the native editor. Preserve
  // supplementary characters and count both selection ends in UTF-16.
  await hit('name')
  await key('ControlOrMeta+a')
  await page.keyboard.insertText('你\u0001🐈&<\ufffe好')
  await expectEdit('name', '你🐈&<好', 6)
  await compare(await ui.evaluate((el) => el.dsl), 'escaped')
  await page.keyboard.insertText('\u000b')
  await expectEdit('name', '你🐈&<好', 6)
  await ui.evaluate((el) => {
    const input = el.querySelector('[data-id=name]')
    input.value = '你\u000b🐈\u000cAB\ud800C\uffff'
    input.setSelectionRange(2, 7, 'backward')
    input.dispatchEvent(new InputEvent('input', { bubbles: true }))
  })
  await expectEdit('name', '你🐈ABC', 1, 5)

  await ui.evaluate((el) => {
    el.dsl = el.dsl
      .replace('focus="name"', 'focus="email"')
      .replace('selection="1:5"', 'selection="0:3"')
  })
  await page.keyboard.type('xyz')
  await expectEdit('email', 'xyz@font.test', 3)
  await page.locator('#reset').click()

  // A separate controlled host round-trips every action. Programmatic focus
  // and selection writes must stay silent even after queued selectionchange.
  await ui.evaluate(async (demo) => {
    const { parse } = await import('./codec.js')
    const root = parse(demo.dsl)
    const control = document.createElement('font-ui')
    demo.replaceWith(control)
    window.events = []
    window.pushEdit = (focus, selection) => {
      if (focus) root.setAttribute('focus', focus)
      else root.removeAttribute('focus')
      if (selection) root.setAttribute('selection', selection)
      else root.removeAttribute('selection')
      control.dsl = new XMLSerializer().serializeToString(root)
    }
    control.addEventListener('ui-action', ({ detail: e }) => {
      window.events.push(e.action)
      if (e.action === 'input') root.querySelector('#' + e.id).setAttribute('value', e.value)
      window.pushEdit(
        e.action === 'blur' ? null : e.id,
        e.start == null ? null : e.start + ':' + e.end,
      )
    })
    window.pushEdit()
  })
  const actions = () =>
    page.evaluate(async () => {
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      return window.events.splice(0)
    })
  const push = (id, selection) =>
    page.evaluate(([id, selection]) => window.pushEdit(id, selection), [id, selection])
  await hit('name', 0.15)
  await key('End')
  await actions()
  await expectEdit('name', 'Ada Chen', 8)
  await push('name', '0:3')
  await expectEdit('name', 'Ada Chen', 0, 3)
  assert.deepEqual(await actions(), [])
  await page.keyboard.type('X')
  await expectEdit('name', 'X Chen', 1)
  assert.deepEqual(await actions(), ['input'])
  await compare(await ui.evaluate((el) => el.dsl), 'replaced')
  await push('email', '0:0')
  await expectEdit('email', '', 0)
  assert.deepEqual(await actions(), [])
  await page.keyboard.type('Z')
  await expectEdit('email', 'Z', 1)
  assert.deepEqual(await actions(), ['input'])

  // Interleave echoes with two updates of one native composition session.
  await push('name', '0:6')
  const session = await page.context().newCDPSession(page)
  for (const text of ['ni', 'nihao']) {
    await session.send('Input.imeSetComposition', {
      text,
      selectionStart: text.length,
      selectionEnd: text.length,
    })
    await ui.evaluate((el) => {
      el.dsl = el.dsl
    })
    await expectEdit('name', text, text.length)
  }
  await session.send('Input.insertText', { text: '你好' })
  await expectEdit('name', '你好', 2)
  assert.deepEqual(await actions(), ['input', 'input', 'input'])
  await compare(await ui.evaluate((el) => el.dsl), 'composed')
  await push('save')
  assert.equal(await page.evaluate(() => document.activeElement.dataset.id), 'save')
  await push(null)
  assert.ok(await ui.evaluate((el) => !el.contains(document.activeElement)))
  assert.deepEqual(await actions(), [])
  await page.reload()
  await ui.waitFor()
  await page.evaluate(() => document.fonts.ready)
}
