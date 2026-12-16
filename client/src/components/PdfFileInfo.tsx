import { useId } from 'react' // Tạo mã tiêu đề riêng cho mỗi khung thông tin.
import { formatSize } from '../fileFormat' // Hiển thị dung lượng giống danh sách đã lưu.
import Button from './Button' // Dùng nút chung cho thao tác xem PDF.

export type PdfDetails = { // Thông tin của tệp đang được xem.
  name: string // Tên tệp do trình duyệt cung cấp.
  size: number // Dung lượng gốc tính bằng byte.
  pages: number | null // Số trang sau khi phân tích tài liệu.
  error?: string // Thông báo khi chưa đọc được số trang.
  previewUrl?: string // Địa chỉ cục bộ dùng khi có thể mở PDF.
} // Kết thúc kiểu thông tin tệp.

// Hiển thị thông tin PDF và nút xem nhỏ cạnh tiêu đề.
export default function PdfFileInfo({ name, size, pages, error, previewUrl }: PdfDetails) { // Nhận kết quả đọc từ trang Nạp Dữ liệu.
  const headingId = useId() // Liên kết khung kết quả với tiêu đề của chính nó.
  return ( // Gom metadata, lỗi và hành động vào cùng khung.
    <section __id="selected-pdf-info" className="pdf-result" aria-labelledby={headingId}>{/* Đặt tên cho vùng kết quả. */}
      <div __id="selected-pdf-heading" className="pdf-result-heading">{/* Đặt nút xem trên hàng tiêu đề. */}
        <h2 __id="selected-pdf-title" id={headingId}>Thông tin tệp</h2>{/* Hiển thị tiêu đề của tệp đã chọn. */}
        {previewUrl ? ( // Chỉ mở tệp sau khi xác định đây là PDF.
          <Button __id="selected-pdf-preview" compact href={previewUrl} target="_blank" rel="noopener noreferrer">Xem file</Button> // Mở PDF cục bộ bằng tab mới.
        ) : ( // Tạm khóa nút trong lúc đọc hoặc khi PDF bị lỗi.
          <Button __id="selected-pdf-preview" compact disabled>Xem file</Button> // Giữ vị trí của thao tác xem tài liệu.
        )}{/* Kết thúc nút xem PDF. */}
      </div>{/* Kết thúc hàng tiêu đề. */}
      <dl __id="selected-pdf-details" aria-live="polite">{/* Cập nhật thông tin cho trình đọc màn hình. */}
        <dt __id="selected-pdf-name-label">Tên tệp</dt><dd __id="selected-pdf-name">{name}</dd>{/* Hiển thị tên tệp gốc. */}
        <dt __id="selected-pdf-size-label">Dung lượng</dt><dd __id="selected-pdf-size">{formatSize(size)}</dd>{/* Hiển thị kích thước của tệp. */}
        <dt __id="selected-pdf-pages-label">Số trang</dt><dd __id="selected-pdf-pages">{pages ?? (error ? 'Chưa xác định' : 'Đang đọc…')}</dd>{/* Hiển thị số trang hoặc trạng thái đọc. */}
      </dl>{/* Kết thúc các trường mô tả PDF. */}
      {error && <p __id="selected-pdf-error" className="error" role="alert">{error}</p>}{/* Báo lý do nếu chưa đọc được tệp. */}
    </section> // Kết thúc phần thông tin tệp.
  ) // Trả giao diện kết quả.
} // Kết thúc component thông tin PDF.
