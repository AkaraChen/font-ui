// The font can exceed the default DevTools response cache. Give a
// page without workers a separate observer on its existing target.
export async function observePageFont(page, url, bytes) {
  const client = await page.context().newCDPSession(page)
  await client.send('Network.enable', {
    maxResourceBufferSize: bytes * 2, maxTotalBufferSize: bytes * 4
  })
  let requestId
  client.on('Network.responseReceived', event => {
    if (event.response.url === url) requestId = event.requestId
  })
  return async () => {
    try {
      if (!requestId) throw new Error('Missing page font response')
      const { body, base64Encoded } = await client.send('Network.getResponseBody', { requestId })
      if (!base64Encoded) throw new Error('Expected binary font response')
      return Buffer.from(body, 'base64')
    } finally {
      await client.detach()
    }
  }
}

// For pages that load the font inside a worker, give the worker a
// separate observer room for the original response. Synchronize the very
// first font request with the inspector, then continue it unchanged.
// No synthetic response, second fetch or injected application code.
export async function observeFont(page, url, bytes) {
  const client = await page.context().newCDPSession(page)
  const { promise, resolve, reject } = Promise.withResolvers()
  const enabled = Promise.withResolvers()
  // Playwright may resume the new worker before our second CDP session
  // has enabled Network. Let the browser send the request once it has.
  await page.route(url, async route => {
    await enabled.promise
    await route.continue()
  }, { times: 1 })
  const send = (sessionId, id, method, params = {}) =>
    client.send('Target.sendMessageToTarget', {
      sessionId, message: JSON.stringify({ id, method, params })
    }).catch(reject)
  client.on('Target.attachedToTarget', async ({ sessionId, targetInfo }) => {
    if (targetInfo.type === 'worker') {
      await send(sessionId, 1, 'Network.enable', {
        maxResourceBufferSize: bytes * 2, maxTotalBufferSize: bytes * 4
      })
    }
    await send(sessionId, 2, 'Runtime.runIfWaitingForDebugger')
  })
  let request
  client.on('Target.receivedMessageFromTarget', ({ sessionId, message }) => {
    const { id, method, params, result, error } = JSON.parse(message)
    if (error) return reject(new Error(error.message))
    if (id === 1) enabled.resolve()
    if (method === 'Network.responseReceived' && params.response.url === url) {
      request = { sessionId, requestId: params.requestId }
    }
    if (request?.sessionId !== sessionId) return
    if (method === 'Network.loadingFinished' && params.requestId === request.requestId) {
      send(sessionId, 3, 'Network.getResponseBody', { requestId: request.requestId })
    }
    if (id === 3) {
      if (!result.base64Encoded) return reject(new Error('Expected binary font response'))
      resolve(Buffer.from(result.body, 'base64'))
    }
  })
  await client.send('Target.setAutoAttach', {
    autoAttach: true, waitForDebuggerOnStart: true, flatten: false
  })
  const timer = setTimeout(() => {
    enabled.resolve()
    reject(new Error('Missing worker font response'))
  }, 30000)
  // Keep the rejection observable even when the network fails before the
  // page can render and the caller does not reach the asset audit.
  promise.then(() => clearTimeout(timer), () => clearTimeout(timer))
  timer.unref()
  return async () => {
    try {
      return await promise
    } finally {
      await client.detach()
    }
  }
}
