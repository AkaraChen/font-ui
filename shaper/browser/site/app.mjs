const $ = id => document.getElementById(id)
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

// The ink itself receives pointer events. Row origins, colors, curves and
// spacing all come from the shaped buffer and its COLR layers.
function draw({ glyphs, ink, controls }) {
  const focus = document.activeElement?.dataset.row
  const svg = element('svg')
  const rows = new Map()
  let pen = 0
  for (const [gid, , advance, dx, dy] of glyphs) {
    if (!rows.has(dy)) {
      const row = element('g', { transform: 'scale(1 -1)' })
      if (controls) {
        const key = String.fromCharCode(65 + rows.size)
        row.setAttribute('role', 'button')
        row.setAttribute('aria-label', '按钮 ' + key)
        row.setAttribute('tabindex', '0')
        row.dataset.row = key
        const send = () => {
          if (pending) pending.push(key)
          else run(program, tape + key)
        }
        row.onclick = send
        row.onkeydown = event => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault()
            if (!event.repeat) send()
          }
        }
      }
      svg.append(row)
      rows.set(dy, row)
    }
    for (const [fill, d] of ink[gid]) {
      if (d) rows.get(dy).append(element('path', { fill, d, transform: `translate(${pen + dx} ${dy})` }))
    }
    pen += advance
  }
  output.replaceChildren(svg)
  const { x, y, width, height } = svg.getBBox()
  svg.setAttribute('viewBox', [x, y, width, height].join(' '))
  if (focus) svg.querySelector(`[data-row="${focus}"]`)?.focus({ preventScroll: true })
}

async function render(text, events) {
  const input = text + (text.endsWith('\n') ? '' : '\n') + '--' + events
  $('raw').textContent = input
  $('glyphs').textContent = ''
  $('stats').textContent = ''
  const { result, ms } = await shape(input, !enabled.checked)
  $('stats').textContent = `${result?.glyphs.length ?? 0} 字形 · ${ms} ms`
  if (!result) {
    output.replaceChildren()
    throw new Error(enabled.checked ? '排版失败，请检查输入字符和长度。' : 'Wasm 表已关闭，HarfBuzz 排版失败。')
  }
  $('glyphs').textContent = result.glyphs.map(g => g.join('\t')).join('\n')
  draw(result)
  if (!result.controls) throw new Error('字体未返回按钮。可恢复上次成功的排版。')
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
    // The iterator also sees input received while awaiting later frames.
    for (const key of pending) await render(program, tape + key)
  } catch (error) {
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
  $('lines').textContent = source.value.split('\n').map((_, i) => i + 1).join('\n')
  $('lines').scrollTop = source.scrollTop
}
source.oninput = lines
source.onscroll = () => { $('lines').scrollTop = source.scrollTop }
$('apply').onclick = () => replace(source.value)
$('reset').onclick = () => replace(program)
$('restore').onclick = () => {
  source.value = program
  lines()
  replace(program, tape)
}
enabled.onchange = () => replace(program, tape)
try {
  const response = await fetch('./double.lua')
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

// Re-run the same bytes after a width change. SVG scales continuously while
// resizing. Changing the height or entering an error must not trigger retries.
let width
new ResizeObserver(([entry]) => {
  const next = entry.contentRect.width
  if (width !== undefined && width !== next) {
    clearTimeout(resizeTimer)
    resizeTimer = setTimeout(() => {
      if (!pending && !notice.textContent && enabled.checked) run(program, tape)
    }, 100)
  }
  width = next
}).observe(output)
