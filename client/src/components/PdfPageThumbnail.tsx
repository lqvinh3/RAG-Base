import type { PDFDocumentProxy } from 'pdfjs-dist'
import Button from './Button'
import PdfPageImage from './PdfPageImage'

type Props = {
  pdf: PDFDocumentProxy
  page: number
  excluded: boolean
  disabled: boolean
  onToggle: (page: number) => void
  onZoom: (page: number) => void
}

// Tách nút kính lúp khỏi nút đánh dấu X để hai thao tác hoạt động độc lập.
export default function PdfPageThumbnail({ pdf, page, excluded, disabled, onToggle, onZoom }: Props) {
  return (
    <li __id={'vtdb-page-' + page} className="vtdb-page-item">
      <Button __id={'vtdb-toggle-page-' + page} className="vtdb-thumbnail" variant="plain"
        aria-label={'Bỏ qua trang ' + page} aria-pressed={excluded} disabled={disabled} onClick={() => onToggle(page)}>
        <span __id={'vtdb-page-preview-' + page} className="vtdb-thumbnail-preview">
          <PdfPageImage pdf={pdf} page={page} />
          {excluded && <span __id={'vtdb-page-cross-' + page} className="vtdb-thumbnail-cross" aria-hidden="true" />}
        </span>
        <span __id={'vtdb-page-number-' + page}>Trang {page}</span>
      </Button>
      <Button __id={'vtdb-zoom-page-' + page} className="vtdb-zoom-button" compact variant="secondary"
        disabled={disabled} aria-label={'Phóng to trang ' + page} onClick={() => onZoom(page)}>
        <span __id={'vtdb-zoom-icon-' + page} className="vtdb-zoom-icon" aria-hidden="true" />
      </Button>
    </li>
  )
}
