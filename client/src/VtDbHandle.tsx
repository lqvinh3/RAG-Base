import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import type { PDFDocumentLoadingTask, PDFDocumentProxy } from 'pdfjs-dist'
import { api, ApiError, errorMessage } from './api'
import Button from './components/Button'
import PdfPagePreviewDialog from './components/PdfPagePreviewDialog'
import PdfPageThumbnail from './components/PdfPageThumbnail'
import { fetchSavedPdf, startVectorDb } from './fileApi'
import type { SavedPdf } from './fileApi'
import { openPdf } from './pdf'
import { useSession } from './sessionContext'

// Dùng ID trong URL để có thể mở lại trang sau khi tải lại hoặc đăng nhập.
export default function VtDbHandle() {
  const [params] = useSearchParams()
  const fileId = Number(params.get('fileId'))
  if (!Number.isSafeInteger(fileId) || fileId < 1) {
    return (
      <section __id="vtdb-missing-file" className="workspace-page">
        <p __id="vtdb-missing-message">Chọn PDF trong danh sách Nạp Dữ liệu để tạo dữ liệu vector.</p>
        <Button __id="vtdb-missing-back" href="/NapDuLieu" variant="secondary">Về Nạp Dữ liệu</Button>
      </section>
    )
  }
  return <VectorPageSelection key={fileId} fileId={fileId} />
}

// Tải thông tin PDF theo phiên và giữ lựa chọn bỏ trang hoặc phóng to.
function VectorPageSelection({ fileId }: { fileId: number }) {
  const { request, signingOut } = useSession()
  const navigate = useNavigate()
  const [ready, setReady] = useState<{ file: SavedPdf; pdf: PDFDocumentProxy } | null>(null)
  const file = ready?.file
  const [excluded, setExcluded] = useState(new Set<number>())
  const [zoomPage, setZoomPage] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [starting, setStarting] = useState(false)
  const submission = useRef<AbortController | null>(null)
  const loading = !file && !error

  // Tải PDF gốc một lần và chia sẻ tài liệu PDF.js giữa ô nhỏ và hộp thoại.
  useEffect(() => {
    const controller = new AbortController()
    let task: PDFDocumentLoadingTask | undefined
    async function load() {
      try {
        const [record, blob] = await request((token, signal) => Promise.all([
          api<SavedPdf>('/files/' + fileId, { signal }, token),
          fetchSavedPdf(fileId, token, signal),
        ]), controller.signal)
        const data = await blob.arrayBuffer()
        controller.signal.throwIfAborted()
        task = openPdf(data)
        const pdf = await task.promise
        if (pdf.numPages !== record.pages) throw new Error('Số trang PDF không khớp.')
        if (!controller.signal.aborted) setReady({ file: record, pdf })
      } catch (reason) {
        if (!controller.signal.aborted) {
          setError(reason instanceof ApiError ? errorMessage(reason) : 'Không đọc được PDF trong trình duyệt.')
        }
      }
    }
    void load()
    return () => {
      controller.abort()
      submission.current?.abort()
      void task?.destroy().catch(() => undefined)
    }
  }, [fileId, request])

  // Bấm lại trang đã bỏ qua để đưa trang đó vào danh sách xử lý.
  function togglePage(page: number) {
    setExcluded((previous) => {
      const next = new Set(previous)
      if (next.has(page)) next.delete(page)
      else next.add(page)
      return next
    })
  }

  // Chỉ quay về thư viện khi server đã nhận công việc vào hàng chờ.
  async function start() {
    if (!file || signingOut || submission.current || excluded.size === file.pages) return
    const controller = new AbortController()
    submission.current = controller
    setStarting(true)
    setError('')
    try {
      const pages = [...excluded].sort((first, second) => first - second)
      await request((token, signal) => startVectorDb(file, pages, token, signal), controller.signal)
      if (!controller.signal.aborted) navigate('/NapDuLieu', { replace: true })
    } catch (reason) {
      if (!controller.signal.aborted) setError(errorMessage(reason))
    } finally {
      submission.current = null
      if (!controller.signal.aborted) setStarting(false)
    }
  }

  return (
    <section __id="vtdb-handle" className="vtdb-handle">
      <header __id="vtdb-header" className="vtdb-header">
        <div __id="vtdb-document">
          <h1 __id="vtdb-title">{file ? file.fileName + file.extention : 'Create VectorDB'}</h1>
          {file && <p __id="vtdb-instructions" className="pdf-hint">{file.pages} trang · Bấm vào trang để đánh dấu X và bỏ qua.</p>}
        </div>
        <Button __id="vtdb-back" variant="secondary" onClick={() => navigate('/NapDuLieu')} disabled={starting}>Quay lại</Button>
      </header>
      {loading && <p __id="vtdb-loading" role="status">Đang tải PDF…</p>}
      {ready && (
        <ol __id="vtdb-pages" className="vtdb-pages" aria-label="Các trang PDF">
          {Array.from({ length: ready.file.pages }, (_, index) => (
            <PdfPageThumbnail key={index + 1} pdf={ready.pdf} page={index + 1}
              excluded={excluded.has(index + 1)} disabled={starting || signingOut} onToggle={togglePage} onZoom={setZoomPage} />
          ))}
        </ol>
      )}
      {file && (
        <footer __id="vtdb-actions" className="vtdb-actions">
          <p __id="vtdb-excluded-count" className="pdf-hint" role="status">Bỏ qua {excluded.size}/{file.pages} trang</p>
          {excluded.size === file.pages && <p __id="vtdb-keep-page" className="error">Hãy giữ ít nhất một trang để xử lý.</p>}
          <Button __id="vtdb-start" onClick={start} disabled={starting || signingOut || excluded.size === file.pages}>
            {starting ? 'Đang gửi…' : 'Create Vector DB Process'}
          </Button>
        </footer>
      )}
      {ready && zoomPage !== null && <PdfPagePreviewDialog key={zoomPage} pdf={ready.pdf} page={zoomPage} onClose={() => setZoomPage(null)} />}
      {error && <p __id="vtdb-error" className="error" role="alert">{error}</p>}
    </section>
  )
}
