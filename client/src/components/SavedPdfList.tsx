import { useNavigate } from 'react-router'
import type { SavedPdf, VectorDbJob } from '../fileApi' // Dùng dữ liệu PDF và tiến độ từ server.
import { formatFileDate, formatSize } from '../fileFormat' // Hiển thị ngày và dung lượng nhất quán.
import { formatRoleNames } from '../roles' // Dùng chung cách ghép tên role với thanh tài khoản.
import Button from './Button' // Dùng nút chung để xem và xóa PDF.
import VectorDbProgress from './VectorDbProgress'

type SavedPdfListProps = { // Khai báo dữ liệu và thao tác của danh sách.
  files: SavedPdf[] // Tệp đã lưu của tài khoản hiện tại.
  vectorJobs: VectorDbJob[] | null // Tiến độ lọc theo tài khoản đăng nhập.
  resumingFileId: number | null // Tệp đang gửi yêu cầu tiếp tục.
  onResume: (file: SavedPdf) => void // Tiếp tục xử lý tệp đã có Step 01.
  onView: (file: SavedPdf) => void // Mở một PDF được chọn.
  onSetRole: (file: SavedPdf) => void // Mở modal chỉnh role cho đúng tệp.
  onDelete: (file: SavedPdf) => void // Mở xác nhận xóa PDF được chọn.
} // Kết thúc thuộc tính danh sách.

// Hiển thị các tệp đã lưu cùng nút xem và xóa.
export default function SavedPdfList({ files, vectorJobs, resumingFileId, onResume, onView, onSetRole, onDelete }: SavedPdfListProps) { // Hiển thị tệp cũ nhất trước.
  const navigate = useNavigate()
  if (!files.length) return <p __id="saved-pdf-empty" className="pdf-hint">Chưa có tệp PDF đã lưu.</p> // Giữ trạng thái trống dễ hiểu.
  const orderedFiles = [...files].sort((first, second) => first.creteAt.localeCompare(second.creteAt) || first.id - second.id) // Dùng ID tăng dần nếu trùng thời gian tạo.
  const jobsByFile = new Map(vectorJobs?.map((job) => [job.fileId, job]))
  return ( // Tạo danh sách có thứ tự cho các bản ghi đã lưu.
    <ol __id="saved-pdf-list" className="saved-pdf-list" role="list">{/* Bắt đầu danh sách tệp của tài khoản. */}
      {orderedFiles.map( // Tạo một nhóm thông tin cho mỗi PDF đã lưu.
        // Dùng ID SQLite để theo dõi đúng tệp khi thêm bản ghi mới.
        (file, index) => {
          const job = jobsByFile.get(file.id)
          const busy = job?.status === 'queued' || job?.status === 'running'
          // Kết quả hoàn tất cũng xác nhận đã qua Step 01, kể cả phản hồi cũ chỉ có status.
          const canResume = job?.status === 'completed' || (job?.completedStep ?? 0) >= 1
          const submitting = resumingFileId === file.id
          return (
          <li key={file.id} __id={'saved-pdf-' + file.id} className="saved-pdf">{/* Khung thông tin của một tệp. */}
            <div __id={'saved-pdf-header-' + file.id} className="saved-pdf-header">{/* Đặt số thứ tự cạnh tên tệp. */}
              <span __id={'saved-pdf-order-' + file.id} className="saved-order" aria-hidden="true">{index + 1}</span>{/* Hiển thị thứ tự hiện tại trong danh sách. */}
              <div __id={'saved-pdf-title-' + file.id} className="saved-pdf-title">{/* Đặt các role ngay dưới tên tệp. */}
                <h3 __id={'saved-pdf-name-' + file.id}>{file.fileName + file.extention}</h3>
                <p __id={'saved-pdf-role-names-' + file.id} className="saved-pdf-meta">(giành cho: {formatRoleNames(file.roles ?? [])})</p>
              </div>
              <div __id={'saved-pdf-actions-' + file.id} className="saved-pdf-actions">{/* Đặt nút xóa bên dưới nút phân quyền. */}
                <Button __id={'saved-pdf-set-role-' + file.id} compact variant="secondary" disabled={file.deletionPending}
                  aria-haspopup="dialog" aria-label={'Set role ' + file.fileName + file.extention} onClick={() => onSetRole(file)}>Set role</Button>
                <Button __id={'saved-pdf-delete-' + file.id} compact variant="danger" disabled={busy} onClick={() => onDelete(file)}
                  aria-haspopup="dialog" aria-label={'Xóa ' + file.fileName + file.extention}>{file.deletionPending ? 'Thử xóa lại' : 'Xóa'}</Button>
              </div>
            </div>{/* Kết thúc hàng tên tệp. */}
            <p __id={'saved-pdf-size-and-pages-' + file.id} className="saved-pdf-meta">{formatSize(file.dung_luong)} · {file.pages} trang</p>{/* Hiển thị dung lượng và số trang. */}
            <footer __id={'saved-pdf-footer-' + file.id} className="saved-pdf-footer">{/* Đặt ngày tạo cạnh nút xem tệp. */}
              <p __id={'saved-pdf-created-at-' + file.id} className="saved-pdf-meta">{formatFileDate(file.creteAt)}</p>{/* Hiển thị giờ địa phương từ thời điểm tạo UTC. */}
              <Button __id={'saved-pdf-vector-db-' + file.id} compact variant="secondary"
                disabled={file.deletionPending || !vectorJobs || busy || job?.status === 'completed' || (canResume && resumingFileId !== null)}
                onClick={() => canResume ? onResume(file) : navigate('/vtdbhandle?fileId=' + file.id)}>
                {submitting ? 'Đang gửi…' : canResume ? 'Tiếp tục' : 'Create VectorDB'}
              </Button>{/* Tiếp tục dùng kết quả đã lưu, còn lượt mới mở trang chọn trang. */}
              <Button __id={'saved-pdf-view-' + file.id} compact variant="secondary" disabled={file.deletionPending} onClick={() => onView(file)} aria-label={'Xem ' + file.fileName + file.extention}>Xem</Button>{/* Mở đúng PDF của mục này. */}
            </footer>{/* Kết thúc hàng cuối của tệp. */}
            {job && !file.deletionPending && <VectorDbProgress job={job} />}{/* Hiển thị toàn bộ thanh tiến độ bên trong đúng nhóm PDF. */}
          </li> // Kết thúc một nhóm thông tin PDF.
          )
        }, // Kết thúc hàm tạo mục tệp.
      )}{/* Kết thúc danh sách tệp. */}
    </ol> // Kết thúc danh sách có thứ tự.
  ) // Trả danh sách PDF đã lưu.
} // Kết thúc component danh sách.
