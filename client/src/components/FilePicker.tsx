import { useRef } from 'react' // Giữ tham chiếu tới ô chọn tệp gốc.
import type { ChangeEvent } from 'react' // Khai báo kiểu sự kiện nhận tệp.
import Button from './Button' // Dùng nút chung để mở hộp thoại.

type FilePickerProps = { // Khai báo dữ liệu cần để chọn tệp.
  __id: string // Tên nhận diện bộ chọn trong DOM.
  accept: string // Loại tệp được hiển thị trong hộp thoại.
  disabled?: boolean // Khóa chọn tệp mới khi đang tải.
  label: string // Tên nút chọn tệp.
  onFiles: (files: File[]) => void // Trả bản sao danh sách tệp cho trang sử dụng.
} // Kết thúc thuộc tính bộ chọn.

// Mở hộp thoại chọn tệp từ một nút có thể dùng bằng bàn phím.
export default function FilePicker({ accept, disabled, label, onFiles, __id: semanticId }: FilePickerProps) { // Ghép nút chung với ô chọn gốc.
  const input = useRef<HTMLInputElement>(null) // Tham chiếu tới ô chọn tệp ẩn.

  // Mở hộp thoại gốc của trình duyệt.
  function openFileDialog() { // Chạy trực tiếp khi người dùng bấm nút.
    input.current?.click() // Đưa thao tác sang ô chọn tệp.
  } // Kết thúc mở hộp thoại.

  // Lấy tệp vừa chọn và cho phép chọn lại cùng tệp.
  function pickFiles(event: ChangeEvent<HTMLInputElement>) { // Nhận sự kiện từ ô chọn tệp.
    const files = Array.from(event.currentTarget.files ?? []) // Giữ danh sách tệp trước khi đặt lại ô nhập.
    event.currentTarget.value = '' // Cho phép lần sau chọn lại tệp trùng tên.
    if (files.length) onFiles(files) // Chỉ báo kết quả khi có tệp được chọn.
  } // Kết thúc tiếp nhận tệp.

  return ( // Cung cấp một nút nhìn thấy và một ô nhận tệp.
    <> {/* Gom bộ chọn gốc và nút kích hoạt vào cùng component. */}
      <input __id={semanticId + '-input'} ref={input} type="file" accept={accept} onChange={pickFiles} disabled={disabled} hidden />{/* Nhận tệp từ hộp thoại hệ thống. */}
      <Button __id={semanticId + '-browse'} variant="secondary" disabled={disabled} onClick={openFileDialog}>{label}</Button>{/* Mở hộp thoại bằng thao tác của người dùng. */}
    </> // Kết thúc nhóm chọn tệp.
  ) // Trả giao diện bộ chọn.
} // Kết thúc component chọn tệp.
