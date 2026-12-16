const fileNumber = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 }) // Dùng dấu thập phân theo tiếng Việt.
const fileDate = new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'medium' }) // Hiện thời gian theo múi giờ trình duyệt.

// Chọn đơn vị dễ đọc cho dung lượng PDF.
export function formatSize(bytes: number): string { // Nhận kích thước thật do trình duyệt hoặc máy chủ đọc.
  if (bytes < 1_000) return fileNumber.format(bytes) + ' B' // Giữ đơn vị byte cho tệp nhỏ.
  if (bytes < 1_000_000) return fileNumber.format(bytes / 1_000) + ' KB' // Đổi sang kilobyte.
  if (bytes < 1_000_000_000) return fileNumber.format(bytes / 1_000_000) + ' MB' // Đổi sang megabyte.
  return fileNumber.format(bytes / 1_000_000_000) + ' GB' // Đổi sang gigabyte khi tệp lớn.
} // Kết thúc định dạng dung lượng.

// Chuyển chuỗi thời gian UTC từ SQLite sang giờ của trình duyệt.
export function formatFileDate(value: string): string { // Nhận chuỗi yyyyMMdd_hh_mm_ss_ms.
  const [date, hour, minute, second, millisecond] = value.split('_') // Tách ngày và các thành phần thời gian.
  const calendar = [date.slice(0, 4), date.slice(4, 6), date.slice(6, 8)].join('-') // Tạo phần ngày ISO.
  const clock = [hour, minute, second].join(':') // Tạo phần giờ ISO.
  const utc = new Date(calendar + 'T' + clock + '.' + millisecond + 'Z') // Đọc mốc giờ với múi giờ UTC.
  return Number.isNaN(utc.valueOf()) ? value : fileDate.format(utc) // Hiển thị mốc đã đổi nếu hợp lệ.
} // Kết thúc định dạng ngày lưu.
