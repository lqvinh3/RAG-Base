import { StrictMode } from 'react' // Bật kiểm tra bổ sung khi phát triển.
import { createRoot } from 'react-dom/client' // Tạo điểm gắn cho ứng dụng React.
import { BrowserRouter } from 'react-router' // Đọc URL để mở đúng trang.
import App from './App' // Nhập bố cục và các tuyến trang.
import SessionProvider from './session' // Đặt phiên đăng nhập bên trên mọi tuyến.
import identifyHeadAssets from './identifyHeadAssets' // Đánh dấu các tài nguyên được Vite chèn vào trang.
import './components/controls.css' // Nạp kiểu dùng chung của các điều khiển.
import './style.css' // Nạp giao diện tối và bố cục của ứng dụng.

identifyHeadAssets() // Bổ sung __id cho thẻ CSS và module được chèn tự động.

createRoot(document.getElementById('root')!).render( // Gắn giao diện tại phần tử đã khai báo trong HTML.
  <StrictMode><BrowserRouter><SessionProvider><App /></SessionProvider></BrowserRouter></StrictMode>, // Giữ nguyên phiên khi điều hướng.
) // Hoàn tất khởi tạo giao diện.
