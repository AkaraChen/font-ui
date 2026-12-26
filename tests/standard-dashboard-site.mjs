import { once } from 'node:events'
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'

function serve(req, res) {
  const name = new URL(req.url, 'http://localhost').pathname.slice(1) || 'index.html'
  if (!/^[\w.-]+\.(html|txt|mjs|lua|ttf)$/.test(name)) return res.writeHead(404).end()
  res.setHeader(
    'content-type',
    name.endsWith('html')
      ? 'text/html'
      : name.endsWith('.mjs')
        ? 'text/javascript'
        : name.endsWith('.ttf')
          ? 'font/ttf'
          : 'text/plain'
  )
  try {
    res.end(readFileSync('dist/standard-dashboard/' + name))
  } catch {
    res.writeHead(404).end()
  }
}

// Let the OS choose an available port and wait for the listener before
// launching a browser. Each test process owns its own static server.
export async function dashboardSite(url) {
  if (url) return url
  const server = createServer(serve)
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  server.unref()
  return 'http://127.0.0.1:' + server.address().port + '/'
}
