import assert from 'node:assert/strict'
import test from 'node:test'
import { createServer, preview } from 'vite'
import { hasMediaType, secureApiPath, secureFetch } from '../src/secure.ts'

test('chỉ tạo đường dẫn thuộc API nội bộ', () => {
  assert.equal(secureApiPath('/files?fileName=Mau.pdf'), '/api/files?fileName=Mau.pdf')
  assert.throws(() => secureApiPath('https://outside.invalid/chat'), TypeError)
})

test('fetch giữ các thiết lập cùng origin và bỏ cache', async (t) => {
  const fetchMock = t.mock.method(globalThis, 'fetch', async () => new Response('{}'))
  await secureFetch('/chat', { method: 'POST', body: '{}', redirect: 'follow', cache: 'force-cache' }, 'fixture-token')
  const [url, options] = fetchMock.mock.calls[0].arguments
  assert.equal(url, '/api/chat')
  assert.equal(options.mode, 'same-origin')
  assert.equal(options.credentials, 'same-origin')
  assert.equal(options.redirect, 'error')
  assert.equal(options.cache, 'no-store')
  assert.equal(options.referrerPolicy, 'no-referrer')
  assert.equal(options.headers.get('Authorization'), 'Bearer fixture-token')
  assert.equal(options.headers.get('Content-Type'), 'application/json')
})

test('kiểm tra đúng media type của JSON và PDF', () => {
  assert.equal(hasMediaType('Application/JSON; charset=utf-8', 'application/json'), true)
  assert.equal(hasMediaType('application/pdf', 'application/pdf'), true)
  assert.equal(hasMediaType('text/html; charset=utf-8', 'application/pdf'), false)
  assert.equal(hasMediaType(null, 'application/json'), false)
})

async function verifyBrowserHeaders(address, isDev) {
  assert.ok(address && typeof address !== 'string')
  const response = await fetch('http://127.0.0.1:' + address.port + '/')
  assert.equal(response.status, 200)
  assert.equal(response.headers.get('x-content-type-options'), 'nosniff')
  assert.equal(response.headers.get('x-frame-options'), 'DENY')
  assert.equal(response.headers.get('referrer-policy'), 'no-referrer')
  assert.match(response.headers.get('permissions-policy'), /camera=\(\)/)
  const csp = response.headers.get('content-security-policy')
  const scripts = csp.split(';').find((part) => part.startsWith('script-src '))
  assert.equal(scripts, isDev ? "script-src 'self' 'unsafe-inline'" : "script-src 'self'")
  assert.match(csp, /frame-ancestors 'none'/)
  assert.doesNotMatch(csp, /upgrade-insecure-requests/)
  await response.text()
}

test('Helmet bảo vệ HTTP của Vite dev', async () => {
  const server = await createServer({ server: { port: 0, hmr: false }, optimizeDeps: { noDiscovery: true, include: [] } })
  try {
    await server.listen()
    await verifyBrowserHeaders(server.httpServer.address(), true)
  } finally {
    await server.close()
  }
})

test('Helmet bảo vệ HTTP của Vite preview với CSP bản build', async () => {
  const server = await preview({ preview: { port: 0 } })
  try {
    await verifyBrowserHeaders(server.httpServer.address(), false)
  } finally {
    await server.close()
  }
})

