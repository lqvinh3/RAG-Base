import { useEffect, useId, useRef } from 'react'
import type { PDFDocumentProxy } from 'pdfjs-dist'
import Button from './Button'
import PdfPageImage from './PdfPageImage'

type Props = { pdf: PDFDocumentProxy; page: number; onClose: () => void }

// Mở ảnh lớn trong hộp thoại và giữ tiêu điểm trên thao tác phóng to.
export default function PdfPagePreviewDialog({ pdf, page, onClose }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  // Hộp thoại gốc hỗ trợ khóa nền và trả tiêu điểm về nút kính lúp.
  useEffect(() => {
    const dialog = dialogRef.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])

  return (
    <dialog __id="vtdb-page-dialog" ref={dialogRef} className="vtdb-page-dialog" aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}>
      <header __id="vtdb-page-dialog-header" className="vtdb-page-dialog-header">
        <h2 __id="vtdb-page-dialog-title" id={titleId}>Trang {page}</h2>
        <Button __id="vtdb-page-dialog-close" autoFocus variant="secondary" compact onClick={onClose}>Đóng</Button>
      </header>
      <PdfPageImage pdf={pdf} page={page} large />
    </dialog>
  )
}
