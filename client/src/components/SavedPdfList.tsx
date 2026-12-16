import type { SavedPdf } from '../fileApi' // Dùng dữ liệu PDF đã được SQLite xác nhận.
import { formatFileDate, formatSize } from '../fileFormat' // Hiển thị ngày và dung lượng nhất quán.
import Button from './Button' // Dùng nút chung để xem và xóa PDF.

type SavedPdfListProps = { // Khai báo dữ liệu và thao tác của danh sách.
  files: SavedPdf[] // Tệp đã lưu của tài khoản hiện tại.
  onView: (file: SavedPdf) => void // Mở một PDF được chọn.
  onDelete: (file: SavedPdf) => void // Mở xác nhận xóa PDF được chọn.
} // Kết thúc thuộc tính danh sách.

// Hiển thị các tệp đã lưu cùng nút xem và xóa.
export default function SavedPdfList({ files, onView, onDelete }: SavedPdfListProps) { // Hiển thị tệp cũ nhất trước.
  if (!files.length) return <p __id="saved-pdf-empty" className="pdf-hint">Chưa có tệp PDF đã lưu.</p> // Giữ trạng thái trống dễ hiểu.
  const orderedFiles = [...files].sort((first, second) => first.creteAt.localeCompare(second.creteAt) || first.id - second.id) // Dùng ID tăng dần nếu trùng thời gian tạo.
  return ( // Tạo danh sách có thứ tự cho các bản ghi đã lưu.
    <ol __id="saved-pdf-list" className="saved-pdf-list" role="list">{/* Bắt đầu danh sách tệp của tài khoản. */}
      {orderedFiles.map( // Tạo một nhóm thông tin cho mỗi PDF đã lưu.
        // Dùng ID SQLite để theo dõi đúng tệp khi thêm bản ghi mới.
        (file, index) => ( // Đặt tên, dung lượng, số trang và ngày trong cùng nhóm.
          <li key={file.id} __id={'saved-pdf-' + file.id} className="saved-pdf">{/* Khung thông tin của một tệp. */}
            <div __id={'saved-pdf-header-' + file.id} className="saved-pdf-header">{/* Đặt số thứ tự cạnh tên tệp. */}
              <span __id={'saved-pdf-order-' + file.id} className="saved-order" aria-hidden="true">{index + 1}</span>{/* Hiển thị thứ tự hiện tại trong danh sách. */}
              <h3 __id={'saved-pdf-name-' + file.id}>{file.fileName + file.extention}</h3>{/* Ghép tên gốc với đuôi PDF. */}
              <Button __id={'saved-pdf-delete-' + file.id} compact variant="danger" onClick={() => onDelete(file)} aria-label={'Xóa ' + file.fileName + file.extention}>Xóa</Button>{/* Mở xác nhận cho đúng tệp ở góc thẻ. */}
            </div>{/* Kết thúc hàng tên tệp. */}
            <p __id={'saved-pdf-size-and-pages-' + file.id} className="saved-pdf-meta">{formatSize(file.dung_luong)} · {file.pages} trang</p>{/* Hiển thị dung lượng và số trang. */}
            <footer __id={'saved-pdf-footer-' + file.id} className="saved-pdf-footer">{/* Đặt ngày tạo cạnh nút xem tệp. */}
              <p __id={'saved-pdf-created-at-' + file.id} className="saved-pdf-meta">{formatFileDate(file.creteAt)}</p>{/* Hiển thị giờ địa phương từ thời điểm tạo UTC. */}
              <Button __id={'saved-pdf-view-' + file.id} compact variant="secondary" onClick={() => onView(file)} aria-label={'Xem ' + file.fileName + file.extention}>Xem</Button>{/* Mở đúng PDF của mục này. */}
            </footer>{/* Kết thúc hàng cuối của tệp. */}
          </li> // Kết thúc một nhóm thông tin PDF.
        ), // Kết thúc hàm tạo mục tệp.
      )}{/* Kết thúc danh sách tệp. */}
    </ol> // Kết thúc danh sách có thứ tự.
  ) // Trả danh sách PDF đã lưu.
} // Kết thúc component danh sách.
