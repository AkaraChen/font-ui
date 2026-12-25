import init from './core.js'

// Only the editor needs a VM. One worker invocation compiles one program.
self.onmessage = async ({ data: source }) => {
  try {
    if (source.includes('\0')) throw Error('源码含有空字符')
    const [lua, compiler] = await Promise.all([
      init(),
      fetch('./compiler.lua').then((r) => r.text()),
    ])
    const result = lua.ccall('compile', 'string', ['string', 'string'], [compiler, source])
    if (!lua.ccall('succeeded', 'number')) throw Error(result || '编译失败')
    self.postMessage({ program: JSON.parse(result) })
  } catch (e) {
    self.postMessage({ error: e.message })
  }
}
