const $ = id => document.getElementById(id)
const viewer = document.querySelector('main')
const layout = viewer.hasAttribute('data-layout')
const source = $('source')
const enabled = $('enabled')
const display = $('display')
const notice = $('notice')
const output = $('output')
const actions = [$('reset'), $('apply'), $('example'), $('restore'), enabled, display]

let worker, face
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

// Coordinates in font units, with the browser's positive y pointing down.
// Layout frames use clusters as targets. Legacy rows use their baseline.
function groups({ glyphs, metrics, frame }) {
  const runs = []
  let pen = 0, run, name = '', row = 0
  for (const [gid, cluster, advance, dx, dy] of glyphs) {
    if (frame && gid === glyphs[0][0]) {
      if (cluster) name += String.fromCharCode(dx)
      continue
    }
    const id = frame ? cluster : dy
    if (id !== run?.id) {
      const key = frame ? (id && String.fromCharCode(id)) : String.fromCharCode(65 + row++)
      run = { id, key, label: frame ? name : '按钮 ' + key, items: [],
        left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity }
      runs.push(run)
      name = ''
    }
    const [cp, bx, by, w, h] = metrics[gid]
    if (!cp) throw new Error('字形缺少可显示的字符映射。')
    const x = pen + dx, y = -dy
    run.items.push({ cp, x, y })
    if (w && h) {
      run.left = Math.min(run.left, x + bx)
      run.top = Math.min(run.top, y - by)
      run.right = Math.max(run.right, x + bx + w)
      run.bottom = Math.max(run.bottom, y - by - h)
    }
    pen += advance
  }
  return runs
}

function typeset(result) {
  const focus = document.activeElement?.dataset.row
  const runs = groups(result)
  const [,,, width, height] = result.glyphs[0]
  const left = result.frame ? 0 : Math.min(...runs.map(r => r.left))
  const top = result.frame ? 0 : Math.min(...runs.map(r => r.top))
  const right = result.frame ? width : Math.max(...runs.map(r => r.right))
  const bottom = result.frame ? -height : Math.max(...runs.map(r => r.bottom))
  const scale = output.clientWidth / (right - left)
  const px = n => n * scale + 'px'
  const page = document.createElement('div')
  page.className = 'typeset'
  page.style.height = px(bottom - top)
  page.style.fontSize = px(result.upem)
  for (const run of runs) {
    let parent = page, x = left, y = top
    if (run.key && run.right > run.left) {
      parent = document.createElement('div')
      target(parent, run.key)
      parent.setAttribute('aria-label', run.label)
      x = run.left
      y = run.top
      parent.style.left = px(x - left)
      parent.style.top = px(y - top)
      parent.style.width = px(run.right - x)
      parent.style.height = px(run.bottom - y)
      page.append(parent)
    }
    for (const item of run.items) {
      const span = document.createElement('span')
      span.style.left = px(item.x - x)
      span.style.top = px(item.y - y)
      span.textContent = String.fromCodePoint(item.cp)
      parent.append(span)
    }
  }
  output.replaceChildren(page)
  if (focus) page.querySelector(`[data-row="${focus}"]`)?.focus({ preventScroll: true })
}

// Only change the document's font set. No reshape or DOM substitution.
function toggleDisplay() {
  if (!face) return
  if (display.checked) document.fonts.add(face)
  else document.fonts.delete(face)
  output.inert = !display.checked
}
display.onchange = toggleDisplay

async function render(text, events) {
  shapedSize = viewport()
  const suffix = layout ? '--@' + shapedSize + ':' : '--'
  const input = text + (text.endsWith('\n') ? '' : '\n') + suffix + events
  $('raw').textContent = input
  $('glyphs').textContent = ''
  $('stats').textContent = ''
  const { result, ms, display: bytes } = await shape(input, !enabled.checked)
  if (bytes) {
    if (face) document.fonts.delete(face)
    // Absolute text origins coincide with the baseline at line-height zero.
    face = await new FontFace('ShapedUI', bytes, {
      ascentOverride: '0%', descentOverride: '0%', lineGapOverride: '0%'
    }).load()
    toggleDisplay()
  }
  $('stats').textContent = `${result?.glyphs.length ?? 0} 字形 · ${ms} ms`
  if (!result) {
    throw new Error(enabled.checked ? '排版失败，请检查输入字符和长度。' : 'Wasm 表已关闭，HarfBuzz 排版失败。')
  }
  $('glyphs').textContent = result.glyphs.map(g => g.join('\t')).join('\n')
  if (!result.controls && !result.frame) {
    throw new Error('字体未返回有效界面，请检查 Lua 源码。可恢复上次成功的排版。')
  }
  typeset(result)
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
