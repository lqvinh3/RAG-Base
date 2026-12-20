import { useEffect, useRef, useState } from 'react'
import type { PDFDocumentProxy, PDFPageProxy, RenderTask } from 'pdfjs-dist'

type Props = { pdf: PDFDocumentProxy; page: number; large?: boolean }

// Tạo ảnh PNG từ PDF đã tải trong trình duyệt, dùng cho cả ô nhỏ và ảnh phóng to.
export default function PdfPageImage({ pdf, page, large = false }: Props) {
  const container = useRef<HTMLSpanElement>(null)
  const [image, setImage] = useState<{ url: string } | { error: true } | null>(null)
  const id = 'vtdb-' + (large ? 'zoom' : 'thumb') + '-' + page

  // Chỉ dựng ảnh nhỏ khi ô gần vùng nhìn, còn ảnh lớn dựng ngay khi mở.
  useEffect(() => {
    const controller = new AbortController()
    let url: string | undefined
    let observer: IntersectionObserver | undefined
    let rendering: RenderTask | undefined

    // Vẽ đúng trang vào canvas tạm rồi xuất PNG để hiển thị bằng thẻ img.
    async function renderImage() {
      let canvas: HTMLCanvasElement | undefined
      let source: PDFPageProxy | undefined
      try {
        source = await pdf.getPage(page)
        controller.signal.throwIfAborted()
        const original = source.getViewport({ scale: 1 })
        const maxSide = large ? 1800 : 440
        const viewport = source.getViewport({ scale: maxSide / Math.max(original.width, original.height) })
        const target = document.createElement('canvas')
        canvas = target
        target.width = Math.ceil(viewport.width)
        target.height = Math.ceil(viewport.height)
        rendering = source.render({ canvas: target, viewport, background: '#ffffff' })
        await rendering.promise
        controller.signal.throwIfAborted()
        const blob = await new Promise<Blob>((resolve, reject) => {
          target.toBlob((png) => png ? resolve(png) : reject(new Error('Không tạo được ảnh PNG.')), 'image/png')
        })
        controller.signal.throwIfAborted()
        url = URL.createObjectURL(blob)
        setImage({ url })
      } catch {
        if (!controller.signal.aborted) setImage({ error: true })
      } finally {
        if (canvas) {
          canvas.width = 0
          canvas.height = 0
        }
        source?.cleanup()
      }
    }

    if (large || !container.current || !('IntersectionObserver' in window)) {
      void renderImage()
    } else {
      observer = new IntersectionObserver((entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) return
        observer?.disconnect()
        void renderImage()
      }, { rootMargin: '220px' })
      observer.observe(container.current)
    }
    return () => {
      observer?.disconnect()
      controller.abort()
      rendering?.cancel()
      if (url) URL.revokeObjectURL(url)
    }
  }, [pdf, page, large])

  return (
    <span __id={id + '-image-frame'} className="vtdb-page-image" ref={container}>
      {image && 'url' in image
        ? <img __id={id + '-image'} src={image.url} alt={large ? 'Nội dung trang ' + page : ''} onError={() => setImage({ error: true })} />
        : <span __id={id + '-image-status'} className="vtdb-image-status" role={large ? 'status' : undefined}>
            {image ? 'Không tạo được ảnh trang' : 'Đang tạo ảnh…'}
          </span>}
    </span>
  )
}
