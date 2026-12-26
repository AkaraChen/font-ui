// Isolate paint order, GPOS Y placement and source segmentation. Pure
// browser text for every probe. Pixel counts are taken from screenshots.
import { chromium, webkit } from 'playwright'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { PNG } from 'pngjs'

const dir = process.env.SHOTS || 'test-results/paint'
mkdirSync(dir, { recursive: true })
const font = readFileSync('dist/standard-dashboard/Standard.ttf', 'base64')
const source = readFileSync('dist/standard-dashboard/loading.lua', 'utf8')
for (const engine of [webkit, chromium]) {
  const name = engine.name()
  const b = await engine.launch(
    engine === webkit
      ? { executablePath: process.env.WK }
      : { channel: 'chromium', executablePath: process.env.CHROME }
  )
  try {
    const p = await b.newPage({ deviceScaleFactor: 2, viewport: { width: 830, height: 440 } })
    await p.setContent(
      '<body style="margin:0"><main style="font:64px/64px Standard;white-space:pre;text-rendering:geometricPrecision;height:440px">.</main>'
    )
    const result = await p.evaluate(
      async ([font, source]) => {
        document.fonts.add(
          await new FontFace(
            'Standard',
            Uint8Array.from(atob(font), (c) => c.charCodeAt(0))
          ).load()
        )
        const n = document.querySelector('main').firstChild
        const cp = String.fromCodePoint
        const widths = []
        const range = new Range()
        for (const [escape, cells, fuel] of [
          [false, 60, 2048],
          [true, 60, 2048],
          [true, 320, 16384],
          [true, 320, 2048],
          [true, 320, 0]
        ]) {
          const t = performance.now()
          n.data =
            '\u01b2'.repeat(cells) +
            Array.from(source, (c) => (c === '\n' ? '\u01a0' : escape ? cp(c.charCodeAt(0) + 512) : c)).join(
              ''
            ) +
            '\u0100' +
            '\u01b0'.repeat(fuel)
          const head = []
          for (let i = 0; i < 5; i++) {
            range.setStart(n, i)
            range.setEnd(n, i + 1)
            head.push(range.getBoundingClientRect().width)
          }
          widths.push({ escape, cells, fuel, head, ms: performance.now() - t })
        }
        const place = (x, y, g) =>
          cp(
            0xf440 + ((x + 8) >> 5),
            0xf640 + ((y + 8) >> 5),
            0xf400 + ((x + 8) & 31),
            0xf600 + ((y + 8) & 31),
            g
          )
        const words = (x, y) =>
          [...'Hello'].map((c, i) => place(x + 18 * i, y, 0xe000 + c.charCodeAt(0))).join('')
        let text = ''
        for (let i = 0; i < 3; i++) {
          const x = i * 270
          const large = place(x, 48, 0xf4200 + 8 * 11 + 8)
          const small = Array.from({ length: 16 }, (_, j) =>
            place(x + 64 * (j % 4), 48 + 64 * (j >> 2), 0xf4200 + 6 * 11 + 6)
          ).join('')
          const ink = words(x + 8, 110) + place(x + 8, 130, 0xe4c0) + place(x + 8, 170, 0xf4300 + 6 * 11 + 6)
          text += words(x + 8, 24) + [large + ink, ink + large, small + ink][i] + words(x + 8, 386)
        }
        n.data = text
        return { widths }
      },
      [font, source]
    )
    const png = PNG.sync.read(await p.screenshot({ path: dir + '/' + name + '-layers.png' }))
    result.ink = [0, 1, 2].map((j) => {
      let count = 0
      for (let y = 180; y < 320; y++)
        for (let x = j * 540; x < j * 540 + 200; x++) if (png.data[(y * png.width + x) * 4] < 160) count++
      return count
    })
    result.version = b.version()
    console.log(name, JSON.stringify(result))
    writeFileSync(dir + '/' + name + '-layers.json', JSON.stringify(result, null, 2))
  } finally {
    await b.close()
  }
}
