import { createContext, useContext } from 'react' // Khai báo và đọc phiên chung.
import type { Session } from './api' // Dùng kiểu phiên do API trả.
import type { RoleId } from './roles'

export type AuthorizedRequest = <T>(run: (token: string, signal: AbortSignal) => Promise<T>, signal?: AbortSignal) => Promise<T> // Dùng một cơ chế xác thực cho yêu cầu riêng tư.
type SessionContextValue = { // Khai báo phiên dùng chung cho các trang.
  session: Session | null // Thông tin và access token của tài khoản hiện tại.
  restoring: boolean // Chờ máy chủ kiểm tra refresh cookie.
  signingOut: boolean // Tạm khóa thao tác khi đang đăng xuất.
  logoutError: string // Báo lỗi nếu chưa thể hoàn tất đăng xuất.
  authenticate: (mode: 'login' | 'register', body: string) => Promise<void> // Gửi biểu mẫu thông qua phiên chung.
  signOut: () => Promise<void> // Thu hồi phiên và xóa access token trong bộ nhớ.
  saveAccountRoles: (roles: RoleId[], signal: AbortSignal) => Promise<void>
  request: AuthorizedRequest // Thực hiện API đã xác thực và thử làm mới một lần.
} // Kết thúc kiểu trạng thái phiên.

export const SessionContext = createContext<SessionContextValue | null>(null) // Chỉ cấp phiên bên trong bộ quản lý chung.

// Dùng phiên hiện tại của ứng dụng trong một trang hoặc một component.
export function useSession() { // Lấy thông tin tài khoản và thao tác phiên.
  const value = useContext(SessionContext) // Đọc phiên từ provider.
  if (!value) throw new Error('Thiếu bộ quản lý phiên.') // Dừng sớm nếu component được gắn sai nơi.
  return value // Trả trạng thái phiên dùng chung.
} // Kết thúc đọc phiên.
