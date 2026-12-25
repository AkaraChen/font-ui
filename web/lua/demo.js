import '../font-ui.js'
import { capacity, mount } from './transport.js'

const $ = (selector) => document.querySelector(selector)
const view = $('font-ui')
const editor = $('#code')
let program, unmount

function start() {
  unmount?.()
  $('#program').textContent = program.map((row) => JSON.stringify(row)).join('\n')
  unmount = mount(view, program, (events) => {
    $('#events').textContent = events.join(' → ') || '还没有点击'
    $('#usage').textContent =
      events.length === capacity ? '已满，请清空后继续' : events.length + ' / ' + capacity
    $('#chars').textContent = view
      .querySelector('.portable')
      .textContent.split('\n')
      .map((row) =>
        Array.from(row, (ch) => ch.charCodeAt(0).toString(16).padStart(4, '0')).join(' '),
      )
      .join('\n')
  })
}

function run() {
  const button = $('#run')
  const worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' })
  button.disabled = true
  editor.readOnly = true
  $('#message').textContent = '正在编译…'
  const timer = setTimeout(() => finish({ error: '编译超时' }), 5000)
  function finish({ program: next, error }) {
    clearTimeout(timer)
    worker.terminate()
    button.disabled = false
    editor.readOnly = false
    if (error) {
      $('#message').textContent = error.replace(/^.*?:\d+: /, '') + '。预览保留上次结果和点击记录。'
      return
    }
    program = next
    start()
    $('#message').textContent = '已运行 · Lua 5.5.1'
  }
  worker.onmessage = (e) => finish(e.data)
  worker.onerror = (e) => finish({ error: e.message || '编译失败' })
  worker.postMessage(editor.value)
}

$('#run').onclick = run
$('#reset').onclick = start
$('#size').onchange = (e) => (view.style.fontSize = e.target.value + 'px')
$('#replay').onchange = (e) => view.classList.toggle('paused', !e.target.checked)
editor.oninput = () => ($('#message').textContent = '已修改 · 点击运行代码更新预览')
const [source, initial] = await Promise.all([
  fetch('./lua/components.lua').then((r) => r.text()),
  fetch('./lua/program.json').then((r) => r.json()),
])
editor.value = source.trim()
program = initial
start()
$('#message').textContent = 'Lua 5.5.1 · 重新运行会清空事件'
$('#run').disabled = $('#reset').disabled = false
