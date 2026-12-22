import { useCallback, useEffect, useRef, useState } from 'react' // Chia sẻ phiên giữa các trang.
import type { ReactNode } from 'react' // Khai báo nội dung nằm trong bộ quản lý phiên.

import { api, ApiError, errorMessage } from './api' // Dùng chung các API tài khoản.
import type { RoleSelection, Session } from './api' // Giữ access token trong bộ nhớ của React.

import { SessionContext } from './sessionContext' // Cấp phiên cho các component ở mọi trang.
import type { RoleId } from './roles'
import type { AuthorizedRequest } from './sessionContext' // Dùng kiểu chung cho các yêu cầu đã xác thực.

// Quản lý một phiên cho Home, Chat và Nạp Dữ liệu.
export default function SessionProvider({ children }: { children: ReactNode }) { // Đặt vòng đời token phía trên các tuyến trang.
  const [session, setSession] = useState<Session | null>(null) // Access token chỉ tồn tại trong bộ nhớ.
  const [restoring, setRestoring] = useState(true) // Bắt đầu kiểm tra cookie phiên.
  const [signingOut, setSigningOut] = useState(false) // Hiển thị trạng thái chờ của nút đăng xuất.
  const [logoutError, setLogoutError] = useState('') // Lưu thông báo nếu chưa thu hồi được phiên.
  const active = useRef<Session | null>(null) // Đọc phiên mới nhất trong các yêu cầu chưa hoàn tất.
  const scope = useRef(new AbortController()) // Hủy các yêu cầu của phiên khi tài khoản thay đổi.
  const broadcast = useRef<BroadcastChannel | null>(null) // Báo đăng xuất tới các tab cùng địa chỉ.
  const signingOutRef = useRef(false) // Chặn hai thao tác đăng xuất cùng lúc.

  // Đổi phiên và hủy các yêu cầu còn dùng tài khoản trước.
  const replaceSession = useCallback((value: Session | null) => { // Đồng bộ token đang dùng và giao diện.
    scope.current.abort() // Không cho kết quả cũ hồi sinh phiên đã đóng.
    scope.current = new AbortController() // Chuẩn bị tín hiệu cho phiên mới.
    active.current = value // Ghi đè token trong bộ nhớ.
    setSession(value) // Thông báo thay đổi cho mọi trang.
  }, []) // Giữ hàm ổn định khi chuyển trang.

  // Khôi phục phiên một lần và nhận thông báo đăng xuất từ tab khác.
  useEffect(() => { // Đặt vòng đời phiên theo ứng dụng thay vì theo trang.
    const restore = new AbortController() // Hủy yêu cầu khôi phục khi bộ quản lý ngừng hoạt động.
    const channel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('chat-sqlite-session') // Không lưu token vào bộ nhớ trình duyệt lâu dài.
    broadcast.current = channel // Dùng kênh này khi máy chủ xác nhận đăng xuất.

    // Lấy access token mới từ refresh cookie HttpOnly.
    async function restoreSession() { // Tự đăng nhập lại nếu cookie còn hiệu lực.
      try { // Kiểm tra phiên với máy chủ khi mở ứng dụng.
        const restored = await api<Session>('/auth/refresh', { method: 'POST', signal: restore.signal }) // Chỉ dùng cookie của cùng địa chỉ.
        if (!restore.signal.aborted) replaceSession(restored) // Chấp nhận kết quả nếu vẫn đang khôi phục.
      } catch (reason) { // Không có phiên thì hiển thị ứng dụng ở trạng thái khách.
        if (!restore.signal.aborted && !(reason instanceof ApiError && reason.status === 401)) setLogoutError(errorMessage(reason)) // Báo lỗi kết nối trên thanh tài khoản.
      } finally { // Luôn kết thúc trạng thái đang kiểm tra nếu ứng dụng còn mở.
        if (!restore.signal.aborted) setRestoring(false) // Hiển thị phiên hoặc trạng thái khách.
      } // Kết thúc khôi phục.
    } // Kết thúc hàm khôi phục.

    if (channel) { // Trình duyệt có hỗ trợ đồng bộ giữa các tab.
      // Xóa access token trong tab này khi một tab khác đã đăng xuất.
      channel.onmessage = (event) => { // Chỉ tiếp nhận tín hiệu đăng xuất.
        if (event.data !== 'signed-out') return // Bỏ qua dữ liệu khác.
        restore.abort() // Không sử dụng kết quả khôi phục đang chờ.
        replaceSession(null) // Xóa token của tab hiện tại.
        setRestoring(false) // Hiển thị trạng thái khách.
        setLogoutError('') // Xóa lỗi của phiên đã đóng.
      } // Kết thúc xử lý thông báo đăng xuất.
    } // Kết thúc cấu hình kênh.
    void restoreSession() // Bắt đầu kiểm tra cookie.
    // Dọn yêu cầu khôi phục và kênh thông báo khi rời ứng dụng.
    return () => { // Không cho các yêu cầu cũ cập nhật React.
      restore.abort() // Dừng khôi phục đang chờ.
      scope.current.abort() // Hủy yêu cầu riêng tư của phiên cuối.
      scope.current = new AbortController() // Chuẩn bị cho lần gắn lại trong chế độ phát triển.
      channel?.close() // Đóng kênh đồng bộ giữa các tab.
      broadcast.current = null // Bỏ kênh đã đóng.
    } // Kết thúc dọn trạng thái.
  }, [replaceSession]) // Không lặp lại khi đổi tuyến hoặc làm mới access token.

  // Cấp phiên chung sau khi máy chủ chấp nhận đăng nhập hoặc đăng ký.
  async function authenticate(mode: 'login' | 'register', body: string) { // Dùng cho mọi biểu mẫu tài khoản.
    const { signal } = scope.current // Gắn yêu cầu với phiên hiện tại.
    const authenticated = await api<Session>('/auth/' + mode, { method: 'POST', body, signal }) // Nhận token do FastAPI phát hành.
    signal.throwIfAborted() // Không ghi lại phiên đã bị đăng xuất trong lúc chờ.
    replaceSession(authenticated) // Hiển thị cùng một tài khoản trên mọi trang.
    setLogoutError('') // Xóa lỗi trước khi đăng nhập.
  } // Kết thúc xác thực tài khoản.

  // Thu hồi JWT và cookie trên FastAPI rồi mới xác nhận đã đăng xuất.
  async function signOut() { // Đăng xuất từ thanh tài khoản ở bất kỳ trang nào.
    if (signingOutRef.current || !active.current) return // Bỏ qua nếu không có phiên hoặc đang hủy phiên.
    const token = active.current.access_token // Giữ tạm Bearer cho yêu cầu thu hồi.
    signingOutRef.current = true // Chặn thao tác lặp ngay trong cùng lượt xử lý.
    setSigningOut(true) // Hiển thị trạng thái đang đăng xuất.
    setLogoutError('') // Xóa lỗi của lần trước.
    scope.current.abort() // Dừng thao tác đang dùng token trước khi thu hồi.
    try { // Chờ máy chủ xóa refresh cookie và ghi thu hồi phiên.
      await api<void>('/auth/logout', { method: 'POST' }, token) // Gửi cả Bearer trong bộ nhớ và cookie của trình duyệt.
      replaceSession(null) // Xóa token và thông tin phiên khỏi tất cả các trang.
      broadcast.current?.postMessage('signed-out') // Yêu cầu các tab cùng địa chỉ bỏ token đã bị thu hồi.
    } catch (reason) { // Nếu máy chủ chưa xác nhận thì giữ khả năng thử lại.
      scope.current = new AbortController() // Cấp lại tín hiệu để ứng dụng tiếp tục hoạt động.
      setLogoutError(errorMessage(reason)) // Hiển thị lỗi thật của thao tác đăng xuất.
    } finally { // Mở lại nút sau khi có kết quả.
      signingOutRef.current = false // Cho phép thao tác sau kết quả hiện tại.
      setSigningOut(false) // Kết thúc trạng thái chờ.
    } // Kết thúc xử lý đăng xuất.
  } // Kết thúc thao tác thu hồi phiên.

  // Thực hiện yêu cầu riêng tư và thử lại một lần với token mới nếu cần.
  const request = useCallback<AuthorizedRequest>(async (run, callerSignal) => { // Dùng lại logic làm mới cho Chat và PDF.
    const account = active.current // Giữ tài khoản ở thời điểm bắt đầu yêu cầu.
    const signal = callerSignal ? AbortSignal.any([scope.current.signal, callerSignal]) : scope.current.signal // Hủy khi trang rời đi hoặc phiên kết thúc.
    signal.throwIfAborted() // Không gửi khi phiên đang đóng.
    if (!account) throw new ApiError('Bạn cần đăng nhập.', 401) // Chặn gửi dữ liệu nếu chưa có tài khoản.
    try { // Thử access token đang giữ trong bộ nhớ.
      const result = await run(account.access_token, signal) // Gọi API của phiên hiện tại.
      signal.throwIfAborted() // Bỏ kết quả nếu đã đăng xuất trong lúc chờ.
      return result // Trả kết quả còn hợp lệ.
    } catch (reason) { // Chỉ làm mới access token sau phản hồi 401.
      signal.throwIfAborted() // Không xin token mới trong lúc đăng xuất.
      if (!(reason instanceof ApiError) || reason.status !== 401) throw reason // Giữ nguyên lỗi không liên quan tới phiên.
    } // Kết thúc lần gọi đầu.
    try { // Khôi phục bằng refresh cookie nếu phiên vẫn còn hiệu lực.
      const refreshed = await api<Session>('/auth/refresh', { method: 'POST', signal }) // Lấy access token mới của cookie hiện tại.
      signal.throwIfAborted() // Không chấp nhận token trả về sau khi đóng phiên.
      if (refreshed.phone !== account.phone) throw new ApiError('Tài khoản đã thay đổi. Hãy đăng nhập lại.', 401) // Không gửi dữ liệu với tài khoản khác.
      active.current = refreshed // Cập nhật access token mà không hủy các tác vụ cùng phiên.
      setSession(refreshed) // Cập nhật thông tin hiển thị của tài khoản.
      const result = await run(refreshed.access_token, signal) // Thử lại đúng một lần.
      signal.throwIfAborted() // Bỏ kết quả nếu yêu cầu đã bị hủy.
      return result // Trả phản hồi sau khi làm mới token.
    } catch (reason) { // Xóa phiên nếu cả refresh token cũng không còn dùng được.
      if (!signal.aborted && reason instanceof ApiError && reason.status === 401) replaceSession(null) // Xóa token cũ khỏi mọi trang.
      throw reason // Cho trang báo lỗi của thao tác hiện tại.
    } // Kết thúc làm mới access token.
  }, [replaceSession]) // Giữ hàm ổn định khi chỉ thay access token.

  // Ghi role của phiên hiện tại, rồi đồng bộ thanh tài khoản từ JSON máy chủ trả về.
  async function saveAccountRoles(roles: RoleId[], signal: AbortSignal) {
    const saved = await request((token, requestSignal) => api<RoleSelection>('/auth/role', {
      method: 'PATCH', body: JSON.stringify({ roles }), signal: requestSignal,
    }, token), signal)
    const current = active.current
    if (current) {
      const updated = { ...current, roles: saved.roles, role: saved.roles[0] ?? null }
      active.current = updated
      setSession(updated)
    }
  }

  return <SessionContext.Provider value={{ session, restoring, signingOut, logoutError, authenticate, signOut, saveAccountRoles, request }}>{children}</SessionContext.Provider> // Cấp chung một phiên cho toàn bộ tuyến React.
} // Kết thúc bộ quản lý phiên.
