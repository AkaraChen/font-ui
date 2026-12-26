import createEngine from './engine.mjs'

const ready = Promise.all([createEngine(), fetch('./experiment.ttf').then(async response => {
  if (!response.ok) throw new Error('字体下载失败')
  return new Uint8Array(await response.arrayBuffer())
})]).then(([engine, bytes]) => {
  const font = engine._malloc(bytes.length)
  engine.HEAPU8.set(bytes, font)
  // The shaper already owns its copy. Transfer the original response once
  // so FontFace sees the exact same bytes, even after going offline.
  return { engine, font, length: bytes.length, display: bytes.buffer }
})

self.onmessage = async ({ data: { input, disable } }) => {
  try {
    const state = await ready
    const { engine, font, length, display } = state
    const bytes = new TextEncoder().encode(input)
    const source = engine._malloc(bytes.length)
    engine.HEAPU8.set(bytes, source)
    try {
      const start = performance.now()
      const ptr = engine._shape(font, length, source, bytes.length, disable)
      const ms = Math.round(performance.now() - start)
      const result = ptr ? JSON.parse(engine.UTF8ToString(ptr)) : null
      self.postMessage({ result, ms, display }, display ? [display] : [])
      state.display = null
    } finally {
      engine._free(source)
    }
  } catch (error) {
    self.postMessage({ error: error.message })
  }
}
