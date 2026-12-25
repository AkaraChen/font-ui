const element = (id) => document.getElementById(id)
const stack = element('stack')
const hits = element('hits')
const wire = element('wire')
const message = element('message')
const probe = document.createElement('span')
probe.className = 'run'
probe.id = 'probe'
document.body.append(probe)

const ids = 'ABC'
const limit = 48
let source, tape, width, pitch
// The three measurement glyphs share the same design units as the font's
// colored cells and GPOS offsets. No Lua structure or labels cross this API.
function measure(text) {
  probe.textContent = text
  return probe.getBoundingClientRect().width / parseFloat(getComputedStyle(probe).fontSize)
}

function metrics() {
  width = measure('\ue000')
  const height = measure('\ue001')
  pitch = measure('\ue002')
  if (!(width > pitch && pitch > height && height > 0)) throw new Error('font metrics')
  stack.style.width = width + 'em'
  stack.style.setProperty('--pitch', pitch + 'em')
  stack.style.setProperty('--height', height + 'em')
}

function feedback(button, index) {
  const update = (down) => {
    const active = document.activeElement === button
    const slot = index + (down ? 5 : 2)
    if (active || down) wire.style.setProperty('--state', "'ss0" + slot + "'")
    else wire.style.removeProperty('--state')
  }
  button.onfocus =
    button.onblur =
    button.onpointercancel =
    button.onpointerleave =
    button.onpointerup =
    button.onkeyup =
      () => update(false)
  button.onpointerdown = () => {
    button.focus({ preventScroll: true })
    update(true)
  }
  button.onkeydown = (e) => {
    if (e.key === 'Enter' || e.key === ' ') update(true)
  }
}

function refresh() {
  wire.textContent = source + '--' + tape
  element('source').textContent = wire.textContent
  element('events').textContent = [...tape].join(' → ')
  element('usage').textContent =
    tape.length + ' / ' + limit + (tape.length === limit ? ' 已满' : '')
  element('reset').disabled = !tape
}

function mount() {
  const draft = element('code').value
  let rows = 0
  if (draft.length <= 512 && /^[ -~]+$/.test(draft)) {
    const advance = measure(draft + '--')
    const n = Math.round(advance / width)
    if (n <= ids.length && Math.abs(advance - n * width) < 0.02) rows = n
  }
  message.toggleAttribute('data-error', !rows)
  if (!rows) {
    message.textContent =
      '无法排印。请检查单行语法、变量绑定和长度（最多 512 字符）。' +
      (source ? '保留上次结果和点击记录。' : '')
    return
  }
  hits.replaceChildren()
  wire.style.removeProperty('--state')
  stack.style.height = pitch * rows + 'em'
  for (const id of ids.slice(0, rows)) {
    const button = document.createElement('button')
    button.type = 'button'
    button.setAttribute('aria-label', '按钮 ' + id)
    feedback(button, hits.childElementCount)
    button.onclick = () => {
      if (tape.length === limit) return
      tape += id
      refresh()
    }
    hits.append(button)
  }
  source = draft
  tape = ''
  refresh()
  message.textContent = '已排印 · LuaUI'
}

async function example() {
  const path = element('example').value
  try {
    const response = await fetch(path)
    if (!response.ok) throw new Error()
    const text = await response.text()
    if (element('example').value !== path) return
    element('code').value = text
    mount()
  } catch {
    message.textContent = '示例加载失败。'
  }
}

element('run').onclick = mount
element('reset').onclick = () => {
  tape = ''
  refresh()
}
element('size').onchange = (e) => stack.style.setProperty('--size', e.target.value + 'px')
element('replay').onchange = (e) => stack.style.setProperty('--replay', Number(e.target.checked))
try {
  await document.fonts.load('20px LuaUI')
  metrics()
  element('run').disabled = false
  element('example').onchange = example
  await example()
} catch {
  message.textContent = '字体加载失败，请刷新页面。'
}
