import type { RoleId } from './roles' // Dùng cùng mã role với biểu mẫu.
import { hasMediaType, secureFetch } from './secure'

export type Session = { // Dữ liệu phiên trả về từ FastAPI.
  access_token: string // Giữ JWT trong bộ nhớ của React.
  phone: string // Số điện thoại của tài khoản đang dùng.
  role: RoleId | null // Vai trò đầu tiên cho các client cũ.
  roles: RoleId[] // Các vai trò đã lưu của tài khoản.
  available_roles: RoleId[] // Lựa chọn role lấy từ enum trên server.
} // Kết thúc kiểu phiên.

export type RoleSelection = { roles: RoleId[] } // Các role được chọn trong modal.

export type ChatSession = {
  id: number // Khóa cố định để chọn phiên.
  code: number // Mã hiển thị trong danh sách.
  name: string
  creteAt: string
  turn_count: number // Tổng số lượt hỏi đáp trong phiên.
}

export type Message = { // Dữ liệu cần để hiển thị một tin nhắn.
  id: number // Dùng ID tin nhắn làm khóa của React.
  role: 'a.i' | 'user' // Xác định người gửi tin nhắn.
  text_chat: string // Nội dung dạng văn bản thuần.
  citation_order?: Record<string, Record<string, number>> // Vị trí mục trong Step 04 của từng nguồn.
  session_turn_count?: number | null // Tổng số lượt do server trả ở tin nhắn cuối.
} // Kết thúc kiểu tin nhắn.

export class ApiError extends Error { // Lưu mã HTTP để nhận biết khi phiên đã hết hạn.
  readonly status: number // Giữ mã HTTP để nhận biết lỗi xác thực.

  // Tạo lỗi từ thông báo trả về và mã trạng thái.
  constructor(message: string, status: number) { // Khởi tạo lỗi có mã HTTP.
    super(message) // Chuyển thông báo vào lớp lỗi chuẩn của JavaScript.
    this.status = status // Lưu mã trạng thái trên đối tượng lỗi.
  } // Kết thúc hàm tạo lỗi.
} // Kết thúc lớp lỗi API.

// Gọi FastAPI bằng đường dẫn cùng origin và gửi cookie khi cần.
export async function api<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> { // Trả dữ liệu JSON có kiểu.
  const response = await secureFetch(path, options, token)
  const data = hasMediaType(response.headers.get('Content-Type'), 'application/json')
    ? await response.json().catch(() => undefined)
    : undefined
  if (!response.ok) { // Chuyển lỗi HTTP thành thông báo cho giao diện.
    const message = typeof data?.detail === 'string' ? data.detail : 'Máy chủ chưa xử lý được yêu cầu.' // Dùng thông báo cụ thể nếu có.
    throw new ApiError(message, response.status) // Giữ mã trạng thái cho logic làm mới phiên.
  } // Kết thúc nhánh lỗi.
  if (response.status !== 204 && data === undefined) {
    throw new ApiError('Máy chủ trả dữ liệu sai định dạng.', 502)
  }
  return data as T // Trả dữ liệu theo kiểu của endpoint.
} // Kết thúc gọi API.

// Chuyển lỗi API hoặc mất kết nối sang thông báo tiếng Việt.
export function errorMessage(error: unknown): string { // Chọn thông báo an toàn để hiển thị.
  return error instanceof ApiError ? error.message : 'Không kết nối được với máy chủ. Hãy thử lại.' // Báo lỗi mạng theo cách dễ hiểu.
} // Kết thúc xử lý thông báo.
