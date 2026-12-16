# Chat React và FastAPI

Client dùng React TypeScript và Vite theo [hướng dẫn React](https://react.dev/learn/build-a-react-app-from-scratch). Tin nhắn và tài khoản được lưu trong `server/db/chat.sqlite3`. Các thực thể `ORM_user.py`, `ORM_chat.py` và `ORM_fileUpload.py` tạo bảng từ mã Python khi FastAPI khởi động. Khi thêm bảng, khai báo `ORM_<tên_bảng>.py` và đăng ký thực thể trước khi chạy cập nhật SQLite.

## Chạy bản đã build

Chạy các lệnh sau trong PowerShell tại thư mục `src`. Các thư viện Python được cài vào môi trường `server/myven`.

```powershell
cd client
npm ci
npm run build
cd ../server
.\myven\Scripts\python.exe -m pip install -r requirements.txt
.\myven\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-server-header
```

Mở [http://127.0.0.1:8000](http://127.0.0.1:8000). Khi chưa đăng nhập, ứng dụng chuyển sang `/signin`. Sau khi đăng nhập hoặc đăng ký thành công, ứng dụng mở lại trang đã yêu cầu.

## Sửa giao diện với Vite

Mở PowerShell thứ hai tại `src/client` và chạy `npm run dev`, sau đó mở [http://127.0.0.1:5173](http://127.0.0.1:5173). Vite chuyển API sang cổng FastAPI 8000 theo mặc định. Nếu chạy FastAPI ở cổng khác, đặt `CHAT_API_TARGET` trong `client/.env.local` theo đúng địa chỉ và chạy lại Vite. Cấu hình cục bộ hiện tại dùng cổng 8001 vì cổng 8000 còn một tiến trình cũ.

## Sử dụng

- Vào **Chat** để đăng ký bằng số điện thoại 8–15 chữ số, mật khẩu 8–128 ký tự và vai trò. Bốn mã vai trò là `admin = 1`, `sale = 2`, `customer = 3` và `accounting = 4`. Tài khoản cũ nhận mã `customer` khi FastAPI cập nhật SQLite. Vai trò hiện dùng để lưu và hiển thị thông tin tài khoản.
- Vào **Nạp Dữ liệu** hoặc mở `/NapDuLieu` để chọn hoặc kéo thả PDF. Sau khi đăng nhập, bấm **Lưu file lên server**. Thanh tiến độ hiển thị dữ liệu đã gửi trong khi thao tác lưu còn chờ xác nhận. Danh sách bên trái chỉ thêm tệp mới sau khi FastAPI đã lưu PDF và bản ghi.
- PDF tối đa 128 MiB được lưu trong `server/__USER_UPLOAD_PDF` với tên `fileName__U_UserId_yyyyMMdd_hh_mm_ss_ms.pdf`. Bảng `fileUpload` lưu đường dẫn tương đối, tên tệp, số trang, dung lượng và tài khoản sở hữu. Mỗi người dùng chỉ xem được PDF của tài khoản mình.
- Các bảng ứng dụng dùng `creteAt` và `updateAt` theo mẫu `yyyyMMdd_hh_mm_ss_ms` (UTC, giờ 24 tiếng, ba chữ số mili giây). Tài khoản và tin nhắn cũ chưa có thời gian nhận mốc cập nhật SQLite.
- Đăng ký và đăng nhập đều cấp access token JWT 1 giờ và refresh token 1 ngày trong cookie `HttpOnly`. Tải lại trang hoặc gửi sau khi access token hết hạn sẽ thử khôi phục phiên bằng cookie.
- Thanh tài khoản dùng chung hiển thị số điện thoại và vai trò trên mọi trang. Khi đăng xuất, FastAPI thu hồi cả access token và refresh token của phiên hiện tại trong bảng `revokedSession`, đồng thời xóa refresh cookie. React xóa access token trong bộ nhớ và đồng bộ đăng xuất giữa các tab cùng địa chỉ.
- Chat hiển thị 100 tin nhắn gần nhất của tài khoản. Trợ lý mô phỏng xác nhận nội dung ngay trên máy.
- FastAPI giới hạn theo IP ở 10 lần đăng ký hoặc đăng nhập mỗi phút và 60 yêu cầu API mỗi phút. Bộ đếm dùng bộ nhớ của một tiến trình. CORS và kiểm tra nguồn chỉ cho phép các địa chỉ cục bộ đã cấu hình. [FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/), [thư viện secure](https://pypi.org/project/secure/)
