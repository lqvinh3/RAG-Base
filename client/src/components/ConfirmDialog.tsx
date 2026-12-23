import { useEffect, useId, useRef } from 'react' // Mở modal gốc và gắn nhãn hỗ trợ đọc màn hình.
import type { SyntheticEvent } from 'react' // Khai báo kiểu sự kiện đóng modal.
import Button from './Button' // Dùng nút chung cho cả hai lựa chọn.

type ConfirmDialogProps = { // Khai báo nội dung và các thao tác của hộp thoại.
  question: string // Câu hỏi hiển thị trong modal.
  description?: string // Mô tả những dữ liệu sẽ bị xóa.
  pending: boolean // Khóa nút khi đang chờ máy chủ.
  error: string // Báo lỗi ngay tại hộp thoại để có thể thử lại.
  onCancel: () => void // Trả về màn hình trước khi chọn Có.
  onConfirm: () => void // Chạy thao tác được xác nhận.
} // Kết thúc kiểu thuộc tính của modal.

// Hiển thị hộp thoại xác nhận với hai lựa chọn Không và Có.
export default function ConfirmDialog({ question, description, pending, error, onCancel, onConfirm }: ConfirmDialogProps) { // Nhận nội dung và trạng thái từ trang.
  const dialogRef = useRef<HTMLDialogElement>(null) // Giữ thẻ dialog để mở theo chế độ modal.
  const titleId = useId() // Gắn câu hỏi với tên truy cập của modal.
  const descriptionId = useId() // Gắn phần mô tả với hộp thoại.

  // Mở modal sau khi thẻ dialog được gắn vào trang.
  useEffect(() => { // Cho trình duyệt khóa tương tác bên ngoài và giữ tiêu điểm.
    const dialog = dialogRef.current // Lấy thẻ vừa được dựng.
    dialog?.showModal() // Đặt modal trên phần còn lại của trang.
    return () => dialog?.close() // Đóng modal khi component được gỡ.
  }, []) // Chỉ xử lý theo vòng đời của modal.

  // Dùng phím Escape như nút Không khi chưa gửi hoặc đã hết chờ.
  function cancelFromKeyboard(event: SyntheticEvent<HTMLDialogElement>) { // Đồng bộ thao tác bàn phím với trạng thái React.
    event.preventDefault() // Để trang quyết định lúc nào hộp thoại được đóng.
    if (!pending) onCancel() // Hủy khi không có thao tác đang xử lý.
  } // Kết thúc xử lý phím Escape.

  return ( // Dựng hộp thoại tối cùng hai nút xác nhận.
    <dialog __id="confirm-dialog" ref={dialogRef} className="confirm-dialog" role="alertdialog" aria-labelledby={titleId} aria-describedby={description ? descriptionId : undefined} onCancel={cancelFromKeyboard}>{/* Giữ tương tác bên trong modal. */}
      <h2 __id="confirm-dialog-question" id={titleId}>{question}</h2>{/* Hiển thị câu hỏi xác nhận. */}
      {description && <p __id="confirm-dialog-description" id={descriptionId}>{description}</p>}
      {error && <p __id="confirm-dialog-error" className="error" role="alert">{error}</p>}{/* Cho biết thao tác thất bại để người dùng thử lại. */}
      <div __id="confirm-dialog-actions" className="confirm-dialog-actions">{/* Đặt nút hủy trước để nhận tiêu điểm mặc định. */}
        <Button __id="confirm-dialog-no" variant="secondary" autoFocus disabled={pending} onClick={onCancel}>Không</Button>{/* Đóng hộp thoại và giữ nguyên tệp. */}
        <Button __id="confirm-dialog-yes" variant="danger" disabled={pending} onClick={onConfirm}>{pending ? 'Đang xử lý…' : 'Có'}</Button>{/* Xác nhận thao tác đúng một lần. */}
      </div>{/* Kết thúc các lựa chọn. */}
    </dialog> // Kết thúc hộp thoại xác nhận.
  ) // Trả giao diện modal.
} // Kết thúc component xác nhận.
