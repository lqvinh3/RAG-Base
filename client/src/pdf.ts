import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist/legacy/build/pdf.mjs' // Dùng bản PDF.js tương thích với nhiều phiên bản trình duyệt.
import pdfWorkerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url' // Dùng worker tương thích do Vite đóng gói.

if (!import.meta.env.SSR) GlobalWorkerOptions.workerSrc = pdfWorkerUrl // Trên trình duyệt, chạy worker từ cùng địa chỉ với ứng dụng.

// Nạp bộ giải mã JavaScript dùng cho ảnh JPEG 2000 và JBIG2 trong PDF scan.
export function openPdf(data: ArrayBuffer) {
  return getDocument({ data, stopAtErrors: true, useWasm: false, wasmUrl: '/assets/pdf-decoders/' })
}

// Đọc số trang từ dữ liệu người dùng chọn và dọn bộ đọc sau khi xong.
export async function countPdfPages(file: Blob): Promise<number> { // Chỉ nhận dữ liệu tệp ở máy người dùng.
  const data = await file.arrayBuffer() // Đọc các byte của tệp từ trình duyệt.
  const task = openPdf(data) // Phân tích cấu trúc PDF mà không dựng hình.
  try { // Chờ tài liệu phân tích xong để lấy số trang.
    const pdf = await task.promise // Lấy thông tin tài liệu đã đọc.
    return pdf.numPages // Trả số trang thực tế trong tệp.
  } finally { // Giải phóng tài nguyên cả khi tệp bị lỗi.
    await task.destroy() // Đóng tác vụ PDF.js và bộ xử lý chạy nền.
  } // Kết thúc đọc số trang.
} // Kết thúc hàm đọc PDF.
