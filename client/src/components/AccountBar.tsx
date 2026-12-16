import type { ReactNode } from 'react' // Nhận nút menu di động từ bố cục.
import { ROLE_LABELS } from '../roles' // Hiển thị vai trò theo tên tiếng Việt.
import { useSession } from '../sessionContext' // Đọc phiên dùng chung trên toàn bộ các trang.
import Button from './Button' // Dùng nút chung cho thao tác đăng xuất.

// Hiển thị số điện thoại, vai trò và nút đăng xuất trên thanh đầu trang.
export default function AccountBar({ children }: { children?: ReactNode }) { // Dùng được với bố cục máy tính và di động.
  const { session, restoring, signingOut, signOut, logoutError } = useSession() // Đọc cùng tài khoản ở mọi trang.
  return ( // Dựng một hàng phủ ngang trang.
    <header __id="account-bar" className="account-bar">{/* Thanh tài khoản dùng chung. */}
      <div __id="account-bar-row" className="account-bar-row">{/* Giữ menu và thông tin tài khoản trên cùng hàng. */}
        {children}{/* Chứa nút mở menu khi màn hình hẹp. */}
        <div __id="account-session" className="account-bar-session">{/* Căn thông tin tài khoản và nút về bên phải. */}
          {session ? ( // Chỉ hiển thị số điện thoại và vai trò sau khi xác thực.
            <> {/* Nhóm thông tin phiên và nút đăng xuất. */}
              <p __id="account-identity" className="account-identity">{session.phone} ({ROLE_LABELS[session.role]})</p>{/* Hiển thị số điện thoại và vai trò. */}
              <Button __id="account-signout-button" compact variant="secondary" disabled={signingOut} onClick={signOut}>{signingOut ? 'Đang đăng xuất…' : 'Đăng xuất'}</Button>{/* Thu hồi phiên ngay trên trang đang mở. */}
            </> // Kết thúc nhóm tài khoản đăng nhập.
          ) : ( // Cho biết trạng thái khi chưa có tài khoản.
            <p __id="account-guest-status" className="account-guest">{restoring ? 'Đang kiểm tra phiên…' : 'Chưa đăng nhập'}</p> // Hiển thị trạng thái chung cho khách.
          )}{/* Kết thúc trạng thái tài khoản. */}
        </div>{/* Kết thúc nhóm thông tin bên phải. */}
      </div>{/* Kết thúc hàng điều khiển. */}
      {logoutError && <p __id="account-session-error" className="account-bar-error error" role="alert">{logoutError}</p>}{/* Báo khi chưa thể hoàn tất yêu cầu. */}
    </header> // Kết thúc thanh đầu trang.
  ) // Trả hàng tài khoản dùng chung.
} // Kết thúc component AccountBar.
