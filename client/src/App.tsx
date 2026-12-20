import { lazy, Suspense, useState } from 'react' // Dùng trạng thái menu và tải trang PDF khi cần.
import { Link, Navigate, NavLink, Outlet, Route, Routes, matchPath, parsePath, useLocation } from 'react-router' // Điều hướng và bảo vệ các trang qua React Router.
import Chat from './Chat' // Đưa cuộc trò chuyện vào bố cục riêng tư.
import AuthForm from './components/AuthForm' // Dùng lại biểu mẫu đăng nhập và đăng ký.
import { useSession } from './sessionContext' // Kiểm tra phiên trước khi chọn bố cục.
import Button from './components/Button' // Dùng nút chung cho menu trên màn hình nhỏ.
import AccountBar from './components/AccountBar' // Hiển thị tài khoản trên mọi trang.

const NapDuLieu = lazy(() => import('./NapDuLieu')) // Chỉ tải bộ đọc PDF khi người dùng mở Nạp Dữ liệu.
const VtDbHandle = lazy(() => import('./VtDbHandle')) // Tải màn hình chọn trang khi cần.

// Hiển thị trang chủ và đường dẫn tới các chức năng.
function Home() { // Đặt Home làm màn hình đầu tiên của ứng dụng.
  return ( // Tạo các lối vào chức năng chính.
    <section __id="home-page" className="workspace-page">{/* Khung nội dung trang chủ. */}
      <h1 __id="home-title">Trang chủ</h1>{/* Hiển thị tiêu đề của trang đang mở. */}
      <div __id="home-shortcuts" className="home-links">{/* Bố trí các chức năng cạnh nhau khi đủ chỗ. */}
        <Link __id="home-open-pdf" className="panel home-link" to="/NapDuLieu">{/* Mở trang kiểm tra thông tin tệp PDF. */}
          <strong __id="home-pdf-shortcut-title">Nạp Dữ liệu</strong>{/* Tên chức năng đọc PDF. */}
          <span __id="home-pdf-shortcut-description">Chọn tệp PDF để xem tên tệp và số trang.</span>{/* Cho biết kết quả mà màn hình cung cấp. */}
        </Link>{/* Kết thúc liên kết Nạp Dữ liệu. */}
        <Link __id="home-open-chat" className="panel home-link" to="/chat">{/* Mở trang trò chuyện của tài khoản. */}
          <strong __id="home-chat-shortcut-title">Chat</strong>{/* Tên chức năng trò chuyện. */}
          <span __id="home-chat-shortcut-description">Đăng nhập để xem và tiếp tục cuộc trò chuyện.</span>{/* Nêu điều kiện truy cập lịch sử chat. */}
        </Link>{/* Kết thúc liên kết Chat. */}
      </div>{/* Kết thúc các liên kết chức năng. */}
    </section> // Kết thúc trang chủ.
  ) // Kết thúc nội dung Home.
} // Kết thúc thành phần Home.

// Đặt menu trái và thanh tài khoản cho các trang đã đăng nhập.
function WorkspaceLayout() { // Chỉ dựng bố cục này sau khi xác thực thành công.
  const [menuOpen, setMenuOpen] = useState(false) // Mặc định thu gọn menu trên màn hình nhỏ.

  // Mở hoặc đóng thanh điều hướng trên thiết bị nhỏ.
  function toggleMenu() { // Đảo trạng thái của menu trượt.
    setMenuOpen(!menuOpen) // Cập nhật vị trí của thanh bên.
  } // Kết thúc thao tác mở hoặc đóng.

  // Đóng menu sau khi người dùng chọn chức năng.
  function closeMenu() { // Đưa nội dung chính trở lại phía trước.
    setMenuOpen(false) // Thu gọn thanh bên trên thiết bị nhỏ.
  } // Kết thúc đóng menu.

  return ( // Dựng thanh bên và vùng hiển thị trang.
    <div __id="workspace-layout" className="workspace-shell">{/* Bố trí chung của toàn bộ ứng dụng. */}
      <AccountBar>{/* Dùng chung thanh trên cùng cho tất cả các trang. */}
        <Button __id="workspace-mobile-menu" compact className="mobile-menu-toggle" variant="secondary" aria-controls="sidebar" aria-expanded={menuOpen} onClick={toggleMenu}>{menuOpen ? 'Đóng menu' : 'Menu'}</Button>{/* Mở hoặc đóng thanh bên trên màn hình nhỏ. */}
      </AccountBar>{/* Kết thúc thanh phiên dùng chung. */}
      {menuOpen && <Button __id="workspace-menu-backdrop" variant="plain" className="menu-scrim" aria-label="Đóng menu" tabIndex={-1} onClick={closeMenu} />}{/* Đóng thanh bên khi bấm ra ngoài. */}
      <aside __id="workspace-sidebar" id="sidebar" className={menuOpen ? 'sidebar is-open' : 'sidebar'}>{/* Thanh điều hướng bên trái. */}
        <div __id="workspace-brand" className="sidebar-title">Đồ án 02</div>{/* Hiển thị tên của ứng dụng. */}
        <nav __id="workspace-navigation" aria-label="Điều hướng chính">{/* Liệt kê ba trang đang có. */}
          <NavLink __id="navigation-home" to="/" end onClick={closeMenu}>Trang chủ</NavLink>{/* Quay về màn hình đầu tiên. */}
          <NavLink __id="navigation-pdf" to="/NapDuLieu" onClick={closeMenu}>Nạp Dữ liệu</NavLink>{/* Mở trang chọn và kéo thả PDF. */}
          <NavLink __id="navigation-chat" to="/chat" onClick={closeMenu}>Chat</NavLink>{/* Mở phần đăng ký, đăng nhập và chat. */}
        </nav>{/* Kết thúc menu điều hướng. */}
      </aside>{/* Kết thúc thanh bên. */}
      <main __id="workspace-content" className="workspace-main">{/* Vùng hiển thị nội dung của địa chỉ đang mở. */}
        <Suspense fallback={<p __id="workspace-loading" role="status">Đang mở trang…</p>}>{/* Hiển thị trạng thái trong lúc tải bộ đọc PDF. */}
          <Outlet />{/* Hiển thị trang con đã vượt qua kiểm tra phiên. */}
        </Suspense>{/* Kết thúc phần chờ tải trang PDF. */}
      </main>{/* Kết thúc vùng nội dung chính. */}
    </div> // Kết thúc bố cục ứng dụng.
  ) // Kết thúc giao diện.
} // Kết thúc bố cục riêng tư.


// Chỉ quay lại các địa chỉ nội bộ đang có sau khi đăng nhập.
function signInDestination(candidate: unknown) { // Đọc đích do router ghi trước khi chuyển sang đăng nhập.
  if (typeof candidate !== 'string' || !candidate.startsWith('/') || candidate.startsWith('//')) return '/' // Về Trang chủ nếu không có địa chỉ nội bộ.
  const pathname = parsePath(candidate).pathname ?? '' // Tách đường dẫn để kiểm tra mà vẫn giữ query và hash khi điều hướng.
  const allowed = ['/', '/NapDuLieu', '/vtdbhandle', '/chat'].some((path) => matchPath(path, pathname)) // Chỉ nhận các trang có trong ứng dụng.
  return allowed ? candidate : '/' // Dùng Trang chủ nếu địa chỉ trước đó không khớp.
} // Kết thúc kiểm tra đích điều hướng.


// Chọn trang đăng nhập hoặc bố cục riêng tư dựa trên phiên chung.
export default function App() { // Chặn truy cập tất cả trang ứng dụng tại một chỗ.
  const { session, restoring } = useSession() // Đợi xác nhận refresh cookie trước khi chọn tuyến.
  const location = useLocation() // Giữ địa chỉ đang được mở trước khi chuyển trang.
  if (restoring) { // Tránh hiện nhầm menu hoặc biểu mẫu trong lúc kiểm tra phiên.
    return <main __id="session-check-screen" className="signin-screen"><p __id="session-check-status" role="status">Đang kiểm tra phiên…</p></main> // Chỉ hiển thị trạng thái chờ ở giữa trang.
  } // Kết thúc kiểm tra khôi phục.

  const signIn = session // Chọn nội dung của tuyến đăng nhập riêng.
    ? <Navigate to={signInDestination(location.state?.returnTo)} replace /> // Quay lại trang đã yêu cầu nếu vừa xác thực.
    : <main __id="signin-screen" className="signin-screen"><AuthForm /></main> // Chỉ dựng khung đăng nhập và đăng ký.
  const workspace = session // Chọn bố cục cha của các tuyến được bảo vệ.
    ? <WorkspaceLayout /> // Dựng menu, tài khoản và trang con khi đã đăng nhập.
    : <Navigate to="/signin" replace state={{ returnTo: location.pathname + location.search + location.hash }} /> // Chuyển khách tới đăng nhập và ghi lại đích nội bộ.

  return ( // Đăng ký tuyến đăng nhập riêng và nhóm trang cần có phiên.
    <Routes>{/* Giữ trang đăng nhập bên ngoài bố cục có menu. */}
      <Route path="/signin" element={signIn} />{/* Mở biểu mẫu riêng hoặc quay lại ứng dụng nếu đã đăng nhập. */}
      <Route element={workspace}>{/* Chặn mọi tuyến bên dưới nếu chưa có phiên. */}
        <Route index element={<Home />} />{/* Mở Trang chủ tại địa chỉ gốc. */}
        <Route path="/NapDuLieu" element={<NapDuLieu />} />{/* Mở trang xử lý PDF. */}
        <Route path="/vtdbhandle" element={<VtDbHandle />} />{/* Chọn trang cần bỏ qua trước khi chạy pipeline. */}
        <Route path="/chat" element={<Chat />} />{/* Mở lịch sử và biểu mẫu chat. */}
        <Route path="*" element={<Home />} />{/* Áp dụng chặn cả khi địa chỉ không khớp. */}
      </Route>{/* Kết thúc các tuyến riêng tư. */}
    </Routes> // Kết thúc cấu hình tuyến.
  ) // Trả nội dung ứng với người dùng hiện tại.
} // Kết thúc điều hướng cấp ứng dụng.
