import { useState } from 'react'
import type { ReactNode } from 'react' // Nhận nút menu di động từ bố cục.
import { ROLE, formatRoleNames } from '../roles' // Dùng chung cách hiển thị tên role với danh sách PDF.
import { useSession } from '../sessionContext' // Đọc phiên dùng chung trên toàn bộ các trang.
import Button from './Button' // Dùng nút chung cho thao tác đăng xuất.
import RoleDialog from './RoleDialog'

// Hiển thị số điện thoại, vai trò và nút đăng xuất trên thanh đầu trang.
export default function AccountBar({ children }: { children?: ReactNode }) { // Dùng được với bố cục máy tính và di động.
  const { session, restoring, signingOut, signOut, logoutError, saveAccountRoles } = useSession()
  const [editingAccount, setEditingAccount] = useState<string | null>(null)
  const roles = session?.roles ?? (session?.role == null ? [] : [session.role])
  return ( // Dựng một hàng phủ ngang trang.
    <header __id="account-bar" className="account-bar">{/* Thanh tài khoản dùng chung. */}
      <div __id="account-bar-row" className="account-bar-row">{/* Giữ menu và thông tin tài khoản trên cùng hàng. */}
        {children}{/* Chứa nút mở menu khi màn hình hẹp. */}
        <div __id="account-session" className="account-bar-session">{/* Căn thông tin tài khoản và nút về bên phải. */}
          {session ? ( // Chỉ hiển thị số điện thoại và vai trò sau khi xác thực.
            <> {/* Nhóm thông tin phiên và nút đăng xuất. */}
              <p __id="account-identity" className="account-identity">
                <Button __id="account-edit-role" className="account-role-button" variant="plain"
                  aria-haspopup="dialog" disabled={signingOut} onClick={() => setEditingAccount(session.phone)}>
                  {session.phone} <span __id="account-role-names">({formatRoleNames(roles)})</span>
                </Button>
              </p>
              {editingAccount === session.phone && !signingOut && (
                <RoleDialog title="Chỉnh sửa role cho tài khoản" availableRoles={session.available_roles ?? Object.values(ROLE)}
                  selectedRoles={roles} onClose={() => setEditingAccount(null)} onSave={saveAccountRoles} />
              )}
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
