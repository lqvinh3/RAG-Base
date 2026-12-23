# Báo cáo gia cố và kiểm thử bảo mật

Kiểm tra tập trung vào FastAPI, React và máy chủ Vite. Bộ kiểm thử backend dùng SQLite, khóa phiên, tài khoản và PDF tạo riêng trong thư mục tạm. Bộ kiểm thử frontend đọc HTTP từ Vite trên loopback và mô phỏng Fetch để kiểm tra cách giao diện gửi yêu cầu.

## Phát hiện và vị trí đã sửa

| Phát hiện khi đọc mã | Thay đổi | Tệp |
| --- | --- | --- |
| Hạn mức API dựa trên IP. Các thao tác gọi AI và xử lý tệp cần ngân sách theo tài khoản. | Dùng `limits` với cửa sổ trượt. Giữ 60 lượt API và 10 lượt đăng nhập hoặc đăng ký mỗi phút theo IP. Bổ sung 8 lượt chat, 6 lần tải PDF và 6 lượt tạo hoặc tiếp tục vector mỗi phút theo tài khoản. Phản hồi `429` có `Retry-After`. | `server/chat_with_rag_handle/secure.py`, `server/constants/constants.py`, `server/app.py`, `server/uploads.py` |
| FastAPI giới hạn độ dài trường sau khi đọc JSON. | Kiểm tra `Content-Type` và giới hạn JSON ở 64 KiB theo khai báo lẫn số byte thực nhận. Phản hồi `415` cho định dạng sai và `413` cho nội dung quá lớn. | `server/chat_with_rag_handle/secure.py`, `server/constants/constants.py` |
| Kiểm tra nguồn trình duyệt, CORS và header nằm rải rác trong file khởi động. | Chuyển chính sách API và header FastAPI vào module `secure.py`. CORS dùng danh sách origin cục bộ. Thao tác ghi kiểm tra Origin và Fetch Metadata. API dùng `Cache-Control: no-store`. FastAPI phục vụ bộ header CSP, chống nhúng iframe, chống đoán kiểu tệp, referrer và giới hạn camera, micro, vị trí, thanh toán. | `server/chat_with_rag_handle/secure.py`, `server/app.py` |
| Endpoint mô tả OpenAPI còn mở khi phần giao diện tài liệu đã ẩn. | Tắt route OpenAPI của bản ứng dụng cục bộ. | `server/app.py` |
| Access token cấp gần cuối phiên có thể mang hạn dài hơn phiên. | Chặn access token đã qua hạn phiên và giới hạn hạn token mới theo thời gian còn lại của phiên. | `server/auth.py` |
| Vite đặt một số header thủ công. | Cài Helmet dưới dạng dev dependency và áp dụng cho Vite dev và preview. CSP ở dev cho phép preamble và CSS nội tuyến của Vite. Bản preview áp dụng chính sách script cùng origin. | `client/package.json`, `client/package-lock.json`, `client/vite.config.ts`, `client/src/secure.ts` |
| Các lời gọi API và tải PDF cần dùng cùng kiểm tra URL và định dạng phản hồi. | Tập trung tạo đường dẫn `/api/`, header xác thực, Fetch cùng origin, chặn redirect trên Fetch và bỏ cache. Kiểm tra media type trước khi đọc JSON hoặc mở PDF. Upload XHR dùng chung đường dẫn và header. | `client/src/secure.ts`, `client/src/api.ts`, `client/src/fileApi.ts` |

Cơ sở tham khảo cho kiểm soát truy cập, giới hạn yêu cầu và media type. [OWASP REST Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html) · [OWASP CORS Security](https://cheatsheetseries.owasp.org/cheatsheets/CORS_Security_Cheat_Sheet.html)

Cơ sở cấu hình header phía máy chủ frontend. [Helmet](https://helmet.js.org/) · [Vite Server Options](https://vite.dev/config/server-options.html)

## Kết quả kiểm thử

| Khu vực | Kiểm tra | Kết quả |
| --- | --- | --- |
| Phiên đăng nhập | Yêu cầu thiếu phiên trả 401. Cookie HTTPS có Secure, HttpOnly và SameSite. Refresh token giữ đúng chức năng. Access token hết hạn cùng phiên. JWT của phiên đã đăng xuất bị từ chối. | Đạt |
| Quyền PDF | Tài khoản chủ sở hữu mở được PDF. Tài khoản khác, kể cả role Quản trị trong dữ liệu thử, nhận 404 khi đọc, sửa quyền hoặc xóa PDF. | Đạt |
| Điều tiết tài nguyên | Hạn mức xác thực trả 429 cùng Retry-After. Nhiều access token của một tài khoản dùng chung hạn chat. Tạo và tiếp tục vector dùng chung hạn, riêng với tải PDF. | Đạt |
| Kiểm tra đầu vào | Từ chối media type sai. Từ chối JSON quá lớn cả khi có Content-Length lẫn gửi theo luồng. PDF lỗi bị từ chối và tệp tạm được dọn. | Đạt |
| Chính sách trình duyệt | CORS chỉ cho nguồn cấu hình. Thao tác từ nguồn ngoài bị từ chối. Host ngoài cấu hình và route OpenAPI bị từ chối. Helmet trả header đúng ở cả dev và preview. | Đạt |
| Chat và đường dẫn | Mẫu nhận diện prompt injection hiện cảnh báo trước khi gọi model. Client giới hạn URL API, dùng Fetch cùng origin và kiểm tra media type. | Đạt |

Kết quả tổng cộng **17 kiểm thử backend** và **5 kiểm thử frontend** đạt. Build và lint frontend đạt. `npm audit --audit-level=moderate` báo 0 vấn đề trong các advisory trả về. `pip check` xác nhận các phụ thuộc Python đang cài tương thích.

## Chạy lại kiểm thử

Trong thư mục `server`:

```powershell
.\myven\Scripts\python.exe -X utf8 -B -m unittest discover -s tests -p test_security.py -v
.\myven\Scripts\python.exe -m pip check
```

Trong thư mục `client`:

```powershell
npm run build
npm run lint
node --test tests/secure.test.mjs
npm audit --audit-level=moderate
```

Mã kiểm thử nằm trong `server/tests/test_security.py` và `client/tests/secure.test.mjs`.

## Phạm vi triển khai

Cấu hình đang dành cho ứng dụng chạy cục bộ. Bộ đếm giới hạn đặt trong bộ nhớ của một tiến trình. Khi triển khai nhiều tiến trình cần kho bộ đếm chung. Khi phục vụ ngoài loopback, cấu hình HTTPS và chính sách proxy/origin theo môi trường triển khai. Bộ lọc prompt kiểm tra các mẫu được cấu hình. Quyền truy cập PDF do FastAPI xác minh trên từng tài khoản.
