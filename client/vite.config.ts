import { readFileSync } from 'node:fs' // Đưa bộ giải mã PDF.js đi cùng ứng dụng.
import react from '@vitejs/plugin-react' // Nạp plugin React và hỗ trợ tải lại nhanh.
import helmet from 'helmet'
import { permissionsPolicy } from './src/secure.ts'
import { defineConfig, loadEnv } from 'vite' // Đọc cấu hình backend của từng máy.
import type { Plugin } from 'vite' // Dùng kiểu của phần xử lý HTML.

// PDF.js nạp các bộ giải mã động theo tên gốc, nên giữ cùng đường dẫn cho dev và build.
function pdfImageDecoders(): Plugin {
  const prefix = '/assets/pdf-decoders/'
  const files = new Set([
    'openjpeg_nowasm_fallback.js', 'jbig2_nowasm_fallback.js',
    'LICENSE_OPENJPEG', 'LICENSE_PDFJS_OPENJPEG', 'LICENSE_JBIG2', 'LICENSE_PDFJS_JBIG2',
  ])
  const source = new URL('./node_modules/pdfjs-dist/wasm/', import.meta.url)
  const read = (name: string) => readFileSync(new URL(name, source))

  return {
    name: 'pdf-image-decoders',
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const path = request.url?.split('?')[0]
        if (!path?.startsWith(prefix)) return next()
        const name = path.slice(prefix.length)
        if (!files.has(name)) return next()
        response.setHeader('Content-Type', name.endsWith('.js') ? 'text/javascript' : 'text/plain')
        response.end(read(name))
      })
    },
    generateBundle() {
      for (const name of files) this.emitFile({ type: 'asset', fileName: prefix.slice(1) + name, source: read(name) })
    },
  }
}

const identifyGeneratedHtml: Plugin = { // Bổ sung __id cho thẻ do Vite tạo trong index.html.
  name: 'vite-plugin-semantic-html-ids', // Đặt tên theo chức năng bổ sung mã HTML.
  transformIndexHtml: { // Xử lý HTML sau khi Vite đã chèn tài nguyên.
    order: 'post', // Đợi các thẻ script và link của Vite được sinh.
    // Giữ nguyên mã thẻ đã khai báo và gán mã cho thẻ mới sinh.
    handler(html) { // Dùng chung cho bản phát triển và bản build.
      return html.replace(/<(script|link)\b([^>]*)>/g, (tag: string, element: string, attributes: string) => { // Xét các thẻ tài nguyên.
        if (/\s__id\s*=/.test(attributes)) return tag // Giữ nguyên mã đã có trong nguồn HTML.
        const source = /\s(?:src|href)="([^"]+)"/.exec(attributes)?.[1] // Đọc đường dẫn của tài nguyên.
        if (element === 'link') { // Đánh dấu stylesheet hoặc module tải sớm.
          const preload = /\srel="modulepreload"/.test(attributes) // Nhận biết module cần tải trước.
          const filename = source?.split('/').pop()?.replace(/[^\w-]/g, '-') || 'module' // Tạo mã dựa trên tên module.
          const semanticId = preload ? 'app-preload-' + filename : 'app-bundled-styles' // Gắn mã theo chức năng của liên kết.
          return '<link __id="' + semanticId + '"' + attributes + '>' // Giữ nguyên các thuộc tính do Vite sinh.
        } // Kết thúc nhận diện liên kết.
        const semanticId = source === '/@vite/client' ? 'vite-dev-client-script' : source ? 'app-entry-script' : 'react-refresh-script' // Phân biệt mã ứng dụng và script hỗ trợ dev.
        return '<script __id="' + semanticId + '"' + attributes + '>' // Giữ nguyên các thuộc tính của script.
      }) // Kết thúc đánh dấu tài nguyên.
    }, // Kết thúc biến đổi HTML.
  }, // Kết thúc xử lý điểm vào của trang.
} // Kết thúc cấu hình mã cho thẻ sinh tự động.


// Helmet đặt header tại máy chủ phục vụ React. Chỉ môi trường dev cho phép preamble và CSS nội tuyến của Vite.
function browserSecurity(): Plugin {
  const middleware = (dev: boolean) => helmet({
    contentSecurityPolicy: {
      useDefaults: false,
      directives: {
        defaultSrc: ["'self'"],
        scriptSrc: dev ? ["'self'", "'unsafe-inline'"] : ["'self'"],
        scriptSrcAttr: ["'none'"],
        styleSrc: dev ? ["'self'", "'unsafe-inline'"] : ["'self'"],
        workerSrc: ["'self'"],
        connectSrc: dev ? ["'self'", 'ws://127.0.0.1:*', 'ws://localhost:*'] : ["'self'"],
        imgSrc: ["'self'", 'blob:', 'data:'],
        fontSrc: ["'self'", 'blob:', 'data:'],
        objectSrc: ["'none'"],
        baseUri: ["'none'"],
        frameAncestors: ["'none'"],
        formAction: ["'self'"],
      },
    },
    strictTransportSecurity: false, // Dev và preview chạy HTTP trên loopback.
    xFrameOptions: { action: 'deny' },
  })
  return {
    name: 'browser-security',
    configureServer: (server) => { server.middlewares.use(middleware(true)) },
    configurePreviewServer: (server) => { server.middlewares.use(middleware(false)) },
  }
}

// Dùng cùng cấu hình API khi phát triển và khi xem bản build.
export default defineConfig(({ mode }) => { // Đọc cấu hình theo chế độ của Vite.
  const env = loadEnv(mode, process.cwd(), 'CHAT_API_') // Cho máy cục bộ đặt địa chỉ backend riêng.
  const localServer = { // Giữ một địa chỉ chung cho trang React.
    host: '127.0.0.1', // Chỉ lắng nghe trên máy hiện tại.
    port: 5173, // Dùng cổng được cho phép trong FastAPI.
    strictPort: true, // Báo lỗi nếu cổng này đang bận.
    cors: false, // Giữ tài nguyên Vite trong cùng origin.
    proxy: { '/api': env.CHAT_API_TARGET || 'http://127.0.0.1:8000' }, // Chuyển API và cookie tới FastAPI hiện tại.
    headers: { 'Permissions-Policy': permissionsPolicy },
  } // Kết thúc cấu hình máy chủ cục bộ.
  return { plugins: [browserSecurity(), react(), identifyGeneratedHtml, pdfImageDecoders()], server: localServer, preview: localServer } // Dùng React cho npm run dev và npm run preview.
}) // Xuất cấu hình cho Vite.
