import { useId, useState } from 'react' // Dùng trạng thái biểu mẫu và mã nhãn riêng.
import type { FormEvent } from 'react' // Khai báo sự kiện gửi biểu mẫu.

import { errorMessage } from '../api' // Hiển thị lỗi xác thực bằng tiếng Việt.
import { useSession } from '../sessionContext' // Gửi đăng nhập vào bộ quản lý phiên dùng chung.
import { ROLE, ROLE_LABELS } from '../roles' // Giữ cùng mã và nhãn vai trò.
import Button from './Button' // Dùng nút giao diện chung.
import Dropdown from './Dropdown' // Dùng bộ chọn vai trò chung.
import TextBox from './TextBox' // Dùng ô nhập tài khoản chung.

const roleOptions = Object.values(ROLE).map((role) => ({ value: role, label: ROLE_LABELS[role] })) // Tạo các lựa chọn từ mã vai trò cố định.

// Hiển thị biểu mẫu đăng nhập và đăng ký tại trang riêng.
export default function AuthForm() { // Điều phối xác thực tài khoản.
  const { authenticate, logoutError } = useSession() // Dùng phiên chung và đọc lỗi nếu chưa khôi phục được phiên.
  const id = useId() // Giữ các nhãn riêng cho mỗi biểu mẫu.
  const [isRegister, setIsRegister] = useState(false) // Mở chế độ đăng nhập trước.
  const [busy, setBusy] = useState(false) // Khóa biểu mẫu trong lúc chờ máy chủ.
  const [error, setError] = useState('') // Báo lỗi của biểu mẫu hiện tại.
  const action = isRegister ? 'Đăng ký' : 'Đăng nhập' // Chọn nhãn theo thao tác tài khoản.

  // Gửi số điện thoại, mật khẩu và vai trò khi đăng ký.
  async function submit(event: FormEvent<HTMLFormElement>) { // Gọi API xác thực tương ứng.
    event.preventDefault() // Giữ nội dung trên trang hiện tại.
    if (busy) return // Bỏ qua nếu biểu mẫu đang chờ.
    const form = event.currentTarget // Giữ biểu mẫu để xóa mật khẩu khi hoàn tất.
    const fields = new FormData(form) // Đọc trường nhập của người dùng.
    const credentials = { phone: fields.get('phone'), password: fields.get('password') } // Chuẩn bị dữ liệu xác thực chung.
    const body = JSON.stringify(isRegister ? { ...credentials, role: Number(fields.get('role')) } : credentials) // Chỉ gửi vai trò lúc đăng ký.
    setBusy(true) // Bắt đầu chờ xác thực.
    setError('') // Xóa thông báo cũ trước khi gửi.
    try { // Chờ máy chủ xác thực và trang tải xong nội dung riêng.
      await authenticate(isRegister ? 'register' : 'login', body) // Lưu phiên và cập nhật thanh tài khoản.
      form.reset() // Dọn thông tin xác thực sau khi đã dùng.
    } catch (reason) { // Xử lý lỗi đăng nhập hoặc tải nội dung riêng.
      if (!(reason instanceof DOMException && reason.name === 'AbortError')) setError(errorMessage(reason)) // Không báo lỗi khi thao tác đã bị hủy.
    } finally { // Luôn mở lại các nút thao tác.
      setBusy(false) // Kết thúc trạng thái chờ.
    } // Kết thúc gửi biểu mẫu.
  } // Kết thúc xử lý tài khoản.

  // Đổi thao tác tài khoản và xóa lỗi từ biểu mẫu cũ.
  function switchMode() { // Chuyển giữa đăng ký và đăng nhập.
    setIsRegister(!isRegister) // Đảo chế độ của biểu mẫu.
    setError('') // Giữ trang sạch thông báo lỗi cũ.
  } // Kết thúc đổi chế độ.

  return ( // Hiển thị các điều khiển dùng chung.
    <section __id="signin-panel" className="panel auth" aria-labelledby={id + '-title'}>{/* Khung biểu mẫu tài khoản. */}
      <h1 __id="auth-title" id={id + '-title'}>{action}</h1>{/* Cho biết thao tác đang thực hiện. */}
      <form __id={isRegister ? 'register-form' : 'signin-form'} key={action} onSubmit={submit}>{/* Đặt lại ô nhập mỗi khi đổi chế độ. */}
        <fieldset __id="auth-fields" disabled={busy}>{/* Khóa các trường khi đang gửi. */}
          <TextBox __id="auth-phone" id={id + '-phone'} label="Số điện thoại" name="phone" type="tel" autoComplete="username" placeholder="0901234567" maxLength={16} required />{/* Nhập số đã đăng ký. */}
          <TextBox __id="auth-password" id={id + '-password'} label="Mật khẩu" name="password" type="password" autoComplete={isRegister ? 'new-password' : 'current-password'} minLength={8} maxLength={128} required />{/* Nhập mật khẩu theo chế độ. */}
          {isRegister && <Dropdown __id="auth-role" id={id + '-role'} label="Vai trò" name="role" options={roleOptions} defaultValue={ROLE.customer} required />}{/* Chọn vai trò khi đăng ký. */}
          {(error || logoutError) && <p __id="auth-error" className="error" role="alert">{error || logoutError}</p>}{/* Hiển thị lỗi tài khoản hoặc lỗi kiểm tra phiên. */}
          <Button __id={isRegister ? 'register-submit' : 'signin-submit'} type="submit">{busy ? 'Đang xử lý…' : action}</Button>{/* Gửi thông tin tài khoản. */}
        </fieldset>{/* Kết thúc nhóm trường tài khoản. */}
      </form>{/* Kết thúc biểu mẫu. */}
      <Button __id={isRegister ? 'open-signin-form' : 'open-register-form'} variant="text" disabled={busy} onClick={switchMode}>{isRegister ? 'Về đăng nhập' : 'Tạo tài khoản'}</Button>{/* Chuyển thao tác tài khoản. */}
    </section> // Kết thúc khung tài khoản.
  ) // Hoàn tất hiển thị biểu mẫu.
} // Kết thúc component xác thực.
