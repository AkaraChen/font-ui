import './font-ui.js'
import { compile, parse } from './codec.js'

const $ = (s) => document.querySelector(s)
const ui = document.createElement('font-ui')
const plain = document.createElement('pre')
const initial = (await (await fetch('./profile.ui')).text()).trim()
let dsl = initial,
  mode = 'live'
const xml = new XMLSerializer()
function commit(root) {
  const next = xml.serializeToString(root)
  if (dsl !== next || (mode === 'live' && ui.dsl !== next)) {
    render(next)
    dsl = next
  }
}
function message(s) {
  $('#message').textContent = s
}

function render(source = dsl) {
  const { text, fields, pad } = compile(source)
  const target = mode === 'live' ? ui : plain
  if ($('#view').firstChild !== target) $('#view').replaceChildren(target)
  if (target === ui) ui.dsl = source
  else {
    plain.textContent = text
    plain.className = mode === 'off' ? 'portable off' : 'portable'
    plain.style.fontVariationSettings = '"PADX" ' + pad
  }
  $('#source').replaceChildren(
    ...source.split('\n').map((line) => {
      const row = document.createElement('div')
      for (const part of line.split(/(<\/?\w+|"[^"]*")/g)) {
        if (!part) continue
        if (!/^["<]/.test(part)) {
          row.append(part)
          continue
        }
        const span = document.createElement(part[0] === '"' ? 'i' : 'b')
        span.textContent = part
        row.append(span)
      }
      return row
    }),
  )
  $('#chars').textContent = text
  $('#ranges').textContent =
    'calt = 1    PADX = ' +
    pad +
    '\n\n' +
    fields
      .map(
        (f) => f.id.padEnd(12) + '[' + f.start + ', ' + f.end + ') ' + (f.focused ? '← focus' : ''),
      )
      .join('\n')
}

// Application state consists of the XML string. Validation and submission policy live here.
ui.addEventListener('ui-action', ({ detail: e }) => {
  // An external writer may have supplied a newer valid DSL since the last action.
  const form = parse(ui.dsl)
  const field = (id) => Array.from(form.children).find((n) => n.getAttribute('id') === id)
  const el = field(e.id)
  if (e.action === 'focus') {
    form.setAttribute('focus', e.id)
    if (e.start != null) form.setAttribute('selection', e.start + ':' + e.end)
    else form.removeAttribute('selection')
  }
  if (e.action === 'blur') {
    form.removeAttribute('focus')
    form.removeAttribute('selection')
  }
  if (e.action === 'change') {
    if (el.tagName === 'radio')
      for (const n of form.children) {
        if (n.getAttribute('group') === el.getAttribute('group')) n.removeAttribute('checked')
      }
    if (e.checked) el.setAttribute('checked', 'true')
    else el.removeAttribute('checked')
    message('')
  }
  if (e.action === 'input') {
    el.setAttribute('value', e.value)
    el.removeAttribute('error')
    message('')
  }
  if (e.action === 'input' || e.action === 'select')
    form.setAttribute('selection', e.start + ':' + e.end)
  if (e.action === 'submit') {
    const name = field('name'),
      email = field('email')
    const value = (n) => (n.getAttribute('value') || '').trim()
    if (!value(name)) name.setAttribute('error', 'Enter your name')
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value(email)))
      email.setAttribute('error', 'Enter a valid email address')
    const invalid = form.querySelector('[error]')
    message(invalid ? '请检查标红的字段。' : '已提交，本次演示仅在本地处理。')
    commit(form)
    if (invalid)
      ui.querySelector('[data-id="' + invalid.getAttribute('id') + '"]').focus({
        preventScroll: true,
      })
    return
  }
  commit(form)
})
for (const b of document.querySelectorAll('[data-mode]'))
  b.onclick = () => {
    mode = b.dataset.mode
    for (const tab of b.parentNode.children) tab.setAttribute('aria-pressed', String(tab === b))
    message(
      mode === 'live'
        ? ''
        : mode === 'plain'
          ? '仅保留一个文本节点，交互已移除。'
          : '系统等宽字体显示原始字符。',
    )
    render()
  }
for (const id of ['pad', 'cols'])
  $('#' + id).onchange = (e) => {
    const form = parse(dsl)
    form.setAttribute(id, e.target.value)
    commit(form)
  }
$('#size').onchange = (e) => ($('#view').style.fontSize = e.target.value + 'px')
$('#reset').onclick = () => {
  dsl = initial
  for (const s of document.querySelectorAll('select')) s.value = s.querySelector('[selected]').value
  $('#view').style.fontSize = ''
  $('[data-mode=live]').click()
}
render()
