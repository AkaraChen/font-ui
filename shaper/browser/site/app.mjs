const $ = id => document.getElementById(id)
const viewer = document.querySelector('main')
const layout = viewer.hasAttribute('data-layout')
const source = $('source')
const enabled = $('enabled')
const notice = $('notice')
const output = $('output')
const actions = [$('reset'), $('apply'), $('example'), $('restore'), enabled]

let worker
let program = ''
let tape = ''
let pending = null
let resizeTimer
let shapedSize

function viewport() {
  return output.clientWidth + 'x' + window.innerHeight
}

function shape(input, disable) {
  worker ??= new Worker('./worker.mjs', { type: 'module' })
  return new Promise((resolve, reject) => {
    const fail = message => {
      clearTimeout(timer)
      worker.terminate()
      worker = null
      reject(new Error(message))
    }
    const timer = setTimeout(() => fail('排版超时，已停止本次运行。'), 15000)
    worker.onerror = () => fail('无法加载本地排版器。')
    worker.onmessage = ({ data }) => {
      clearTimeout(timer)
      if (data.error) fail('排版器异常，已停止本次运行。')
      else resolve(data)
    }
    worker.postMessage({ input, disable })
  })
}

function element(tag, attributes = {}) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value)
  return node
}

function target(group, key) {
  group.setAttribute('role', 'button')
  group.setAttribute('tabindex', '0')
  group.dataset.row = key
  const send = () => {
    if (pending) pending.push(key)
    else run(program, tape + key)
  }
  group.onclick = send
  group.onkeydown = event => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      if (!event.repeat) send()
    }
  }
}

// The old column uses a distinct baseline per button. In a layout frame
// clusters explicitly identify targets (zero is passive). Only painted
// glyph paths receive clicks, never an inferred row or bounding rectangle.
function draw({ glyphs, ink, controls, frame }) {
  const focus = document.activeElement?.dataset.row
  const svg = element('svg')
  const [marker, , , width, height] = glyphs[0]
  let pen = 0, group, last, rows = 0, name = ''
  for (const [gid, cluster, advance, dx, dy] of glyphs) {
    if (frame && gid === marker) {
      if (cluster) name += String.fromCharCode(dx)
      continue
    }
    const id = frame ? cluster : dy
    if (id !== last) {
      group = element('g', { transform: 'scale(1 -1)' })
      if (frame && id) {
        target(group, String.fromCharCode(id))
        group.setAttribute('aria-label', name)
        name = ''
      } else if (controls) {
        const key = String.fromCharCode(65 + rows++)
        target(group, key)
        group.setAttribute('aria-label', '按钮 ' + key)
      }
      svg.append(group)
      last = id
    }
    for (const [fill, d] of ink[gid]) {
      if (d) group.append(element('path', { fill, d, transform: `translate(${pen + dx} ${dy})` }))
    }
    pen += advance
  }
  output.replaceChildren(svg)
  if (frame) svg.setAttribute('viewBox', [0, 0, width, -height].join(' '))
  else {
    const box = svg.getBBox()
    svg.setAttribute('viewBox', [box.x, box.y, box.width, box.height].join(' '))
  }
  if (focus) svg.querySelector(`[data-row="${focus}"]`)?.focus({ preventScroll: true })
}

async function render(text, events) {
  shapedSize = viewport()
  const suffix = layout ? '--@' + shapedSize + ':' : '--'
  const input = text + (text.endsWith('\n') ? '' : '\n') + suffix + events
  $('raw').textContent = input
  $('glyphs').textContent = ''
  $('stats').textContent = ''
  const { result, ms } = await shape(input, !enabled.checked)
  $('stats').textContent = `${result?.glyphs.length ?? 0} 字形 · ${ms} ms`
  if (!result) {
    throw new Error(enabled.checked ? '排版失败，请检查输入字符和长度。' : 'Wasm 表已关闭，HarfBuzz 排版失败。')
  }
  $('glyphs').textContent = result.glyphs.map(g => g.join('\t')).join('\n')
  if (!result.controls && !result.frame) {
    throw new Error('字体未返回有效界面，请检查 Lua 源码。可恢复上次成功的排版。')
  }
  draw(result)
  program = text
  tape = events
  $('events').textContent = '--' + tape
  notice.textContent = ''
}

// Only a successful frame commits its history. While the Worker is busy,
// keep raw row addresses, never tapes based on the previous frame.
async function run(text, events) {
  pending = []
  actions.forEach(action => { action.disabled = true })
  notice.classList.remove('error')
  try {
    await render(text, events)
    // Include input received while awaiting later frames.
    let index = 0
    while (index < pending.length || (layout && shapedSize !== viewport())) {
      const next = index < pending.length ? pending[index++] : ''
      await render(program, tape + next)
    }
  } catch (error) {
    output.replaceChildren()
    notice.classList.add('error')
    notice.textContent = error.message
  } finally {
    pending = null
    actions.forEach(action => { action.disabled = false })
    $('apply').disabled = $('reset').disabled = !enabled.checked
    $('reset').disabled ||= !tape
    $('restore').hidden = !notice.classList.contains('error') || !enabled.checked
  }
}

// A reset, program change or recovery starts a new interaction. Retire
// the previous targets before waiting for the new program's first frame.
function replace(text, events = '') {
  clearTimeout(resizeTimer)
  output.replaceChildren()
  run(text, events)
}

function lines() {
  if (!$('lines')) return
  $('lines').textContent = source.value.split('\n').map((_, i) => i + 1).join('\n')
  $('lines').scrollTop = source.scrollTop
}
source.oninput = lines
if ($('lines')) source.onscroll = () => { $('lines').scrollTop = source.scrollTop }
$('apply').onclick = () => replace(source.value)
$('reset').onclick = () => replace(program)
$('restore').onclick = () => {
  source.value = program
  lines()
  replace(program, tape)
}
enabled.onchange = () => replace(program, tape)
try {
  const response = await fetch('./' + viewer.dataset.file)
  if (!response.ok) throw new Error()
  const example = await response.text()
  source.disabled = false
  $('example').onclick = () => {
    source.value = example
    lines()
    enabled.checked = true
    replace(example)
  }
  program = example
  $('example').onclick()
} catch {
  notice.textContent = '加载示例失败，请刷新页面。'
}

// A resize during a request is folded into the next input or produces a
// final frame at the latest size. Never replay a failed or retired program.
function resize() {
  clearTimeout(resizeTimer)
  resizeTimer = setTimeout(() => {
    if (!pending && !notice.textContent && enabled.checked && shapedSize !== viewport()) {
      run(program, tape)
    }
  }, 80)
}
new ResizeObserver(resize).observe(output)
if (layout) window.addEventListener('resize', resize)
