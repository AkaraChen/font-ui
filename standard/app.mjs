// The page lends one surface. Raw programs, pointer positions and logical
// viewport sizes are the only inputs sent to the DOM-free worker.
const canvas = document.querySelector('canvas')
const output = canvas.getContext('bitmaprenderer')
const worker = new Worker('./worker.mjs', { type: 'module' })
function size() {
  return { width: document.documentElement.clientWidth, scale: devicePixelRatio }
}
worker.onmessage = ({ data: { bitmap, width, height, error } }) => {
  if (error) console.warn(error)
  if (bitmap) {
    canvas.style.width = width + 'px'
    canvas.style.height = height + 'px'
    canvas.width = bitmap.width
    canvas.height = bitmap.height
    output.transferFromImageBitmap(bitmap)
  }
}
function apply(source) {
  worker.postMessage({ source, ...size() })
}
apply(await (await fetch('./app.lua')).text())
addEventListener('paste', e => apply(e.clipboardData.getData('text/plain')))
canvas.onclick = e => worker.postMessage({ x: e.offsetX, y: e.offsetY })
let last = size()
function observe() {
  const view = size()
  if (view.width !== last.width || view.scale !== last.scale) {
    worker.postMessage(view)
    last = view
  }
  requestAnimationFrame(observe)
}
observe()
