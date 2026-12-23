import type { RoleId } from './roles'
import { api, ApiError } from './api' // Dùng chung cách gọi và xử lý lỗi HTTP.
import { hasMediaType, secureApiPath, secureFetch, secureRequestHeaders } from './secure'

export type SavedPdf = { // Thông tin PDF được xác nhận đã lưu trong SQLite.
  id: number // Mã mở tệp PDF.
  fileName: string // Tên gốc không gồm đuôi.
  extention: string // Đuôi dùng để hiển thị tên đầy đủ.
  pages: number // Số trang do máy chủ xác minh.
  dung_luong: number // Dung lượng đã ghi vào đĩa.
  creteAt: string // Thời điểm lưu ở định dạng UTC.
  updateAt: string // Thời điểm cập nhật thông tin.
  roles: RoleId[] // Các mã role đã lưu của PDF.
  deletionPending: boolean // PDF đang chờ dọn dữ liệu sau khi xác nhận xóa.
} // Kết thúc kiểu dữ liệu PDF đã lưu.

// Tiến độ từng PDF được trả về từ hàng chờ của máy chủ.
export type VectorDbJob = {
  fileId: number
  status: 'queued' | 'running' | 'paused' | 'completed' | 'failed'
  completedStep: number
  percent: number
  message: string
  savedChunks?: number | null
  totalChunks?: number | null
}

// Gửi tên PDF và số trang đã đánh dấu theo thứ tự gốc.
export function startVectorDb(file: SavedPdf, excludedPages: number[], token: string, signal: AbortSignal) {
  return api<VectorDbJob>('/files/' + file.id + '/vector-db', {
    method: 'POST',
    body: JSON.stringify({ fileName: file.fileName + file.extention, excludedPages }),
    signal,
  }, token)
}

// Tiếp tục bằng các file đã lưu mà không phải gửi lại danh sách trang.
export function resumeVectorDb(fileId: number, token: string, signal: AbortSignal) {
  return api<VectorDbJob>('/files/' + fileId + '/vector-db/resume', { method: 'POST', signal }, token)
}

// Gửi PDF và đo tiến độ dựa trên byte đã chuyển tới máy chủ.
export function savePdf(file: File, token: string, onProgress: (percent: number) => void, signal: AbortSignal): Promise<SavedPdf> { // Dùng XHR cho sự kiện tiến độ tải lên.
  signal.throwIfAborted() // Dừng trước khi khởi tạo nếu trang đã hủy lượt tải.
  return new Promise((resolve, reject) => { // Chờ máy chủ xác nhận lưu tệp và bản ghi.
    const xhr = new XMLHttpRequest() // Tạo yêu cầu có theo dõi toàn bộ lượt chuyển.
    const query = new URLSearchParams({ fileName: file.name }) // Mã hóa an toàn tên gốc của tài liệu.
    xhr.open('POST', secureApiPath('/files?' + query.toString()))
    xhr.responseType = 'json' // Đọc metadata hoặc thông báo lỗi từ FastAPI.
    secureRequestHeaders(undefined, token, 'application/pdf').forEach((value, name) => xhr.setRequestHeader(name, value))
    // Báo tiến độ theo kích thước gốc của tệp.
    xhr.upload.onprogress = (event) => onProgress(Math.min(100, Math.floor(event.loaded / file.size * 100))) // Tính tỷ lệ từ số byte đã gửi.
    // Chuyển sang trạng thái chờ máy chủ khi đã gửi đủ dữ liệu.
    xhr.upload.onload = () => onProgress(100) // Đã gửi xong nhưng chưa xác nhận lưu.
    // Chỉ hoàn tất khi API trả mã tạo bản ghi thành công.
    xhr.onload = () => { // Đọc phản hồi sau khi máy chủ xử lý xong.
      const isJson = hasMediaType(xhr.getResponseHeader('Content-Type'), 'application/json')
      if (xhr.status === 201 && isJson && xhr.response) resolve(xhr.response as SavedPdf)
      else {
        const detail = isJson && typeof xhr.response?.detail === 'string' ? xhr.response.detail : 'Máy chủ chưa lưu được tệp PDF.'
        reject(new ApiError(detail, xhr.status))
      }
    } // Kết thúc nhận kết quả.
    // Trả lỗi kết nối để giao diện mở lại nút.
    xhr.onerror = () => reject(new Error('Lỗi kết nối khi tải PDF.')) // Xử lý mất mạng.
    // Phản hồi khi người dùng rời trang trong lúc tải.
    xhr.onabort = () => reject(new DOMException('Đã hủy tải tệp.', 'AbortError')) // Dừng cập nhật tiến độ.
    // Dừng yêu cầu khi trang hủy lượt tải.
    const abort = () => xhr.abort() // Ngắt kết nối đang truyền dữ liệu.
    // Giải phóng bộ lắng nghe khi lượt tải đã kết thúc.
    xhr.onloadend = () => signal.removeEventListener('abort', abort) // Không giữ yêu cầu sau khi xong.
    signal.addEventListener('abort', abort, { once: true }) // Gắn vòng đời yêu cầu với trang.
    xhr.send(file) // Bắt đầu gửi dữ liệu PDF.
  }) // Chờ phản hồi thực tế từ máy chủ.
} // Kết thúc tải PDF.

// Tải PDF riêng tư bằng access token của người sở hữu.
export async function fetchSavedPdf(id: number, token: string, signal: AbortSignal): Promise<Blob> { // Nhận nội dung PDF để mở trong trình xem.
  const response = await secureFetch('/files/' + id + '/content', { signal }, token)
  if (!response.ok) { // Đọc lỗi thay vì mở phản hồi JSON như PDF.
    const error = await response.json().catch(() => null) // Chỉ dùng thông báo lỗi nếu có JSON.
    throw new ApiError(error?.detail ?? 'Không mở được tệp PDF.', response.status) // Giữ mã HTTP cho xử lý phiên.
  } // Kết thúc xử lý lỗi.
  if (!hasMediaType(response.headers.get('Content-Type'), 'application/pdf')) {
    throw new ApiError('Máy chủ chưa trả nội dung PDF.', 502)
  }
  return response.blob()
}

// Lưu danh sách role của PDF thuộc tài khoản đang đăng nhập.
export function savePdfRoles(id: number, roles: RoleId[], token: string, signal: AbortSignal) {
  return api<SavedPdf>('/files/' + id + '/role', { method: 'PATCH', body: JSON.stringify({ roles }), signal }, token)
}

// Yêu cầu máy chủ xóa PDF theo ID trong danh sách của người dùng.
export async function deleteSavedPdf(id: number, token: string, signal: AbortSignal): Promise<void> { // Chờ xác nhận để cập nhật danh sách.
  await api<void>('/files/' + id, { method: 'DELETE', signal }, token) // Đợi API xác nhận xóa xong PDF, chỉ mục và các bản ghi liên quan.
} // Kết thúc thao tác xóa PDF.
