// Giữ quyền sử dụng thiết bị nhất quán giữa Vite và giao diện bản build.
export const permissionsPolicy = 'camera=(), microphone=(), geolocation=(), payment=()'

const localOrigin = 'https://app.invalid'

// Chuẩn hóa đường dẫn trước khi gắn token và giới hạn vào vùng API.
export function secureApiPath(path: string): string {
  const url = new URL('/api' + path, localOrigin)
  if (!path.startsWith('/') || url.origin !== localOrigin || !url.pathname.startsWith('/api/') || url.hash) {
    throw new TypeError('Đường dẫn API không hợp lệ.')
  }
  return url.pathname + url.search
}

// Dùng cùng cách tạo header cho fetch và XHR tải PDF.
export function secureRequestHeaders(existing?: ConstructorParameters<typeof Headers>[0], token?: string, contentType?: string): Headers {
  const headers = new Headers(existing)
  if (contentType) headers.set('Content-Type', contentType)
  if (token) headers.set('Authorization', 'Bearer ' + token)
  return headers
}

// Chỉ dùng tài nguyên cùng origin và yêu cầu trình duyệt bỏ qua phản hồi cache.
export function secureFetch(path: string, options: RequestInit = {}, token?: string): Promise<Response> {
  return fetch(secureApiPath(path), {
    ...options,
    headers: secureRequestHeaders(options.headers, token, options.body ? 'application/json' : undefined),
    credentials: 'same-origin',
    mode: 'same-origin',
    redirect: 'error',
    cache: 'no-store',
    referrerPolicy: 'no-referrer',
  })
}

// Kiểm tra định dạng mà từng endpoint cam kết trước khi đọc JSON hoặc mở PDF.
export function hasMediaType(contentType: string | null, expected: string): boolean {
  return contentType?.split(';', 1)[0].trim().toLowerCase() === expected
}
