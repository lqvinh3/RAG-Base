// Hiển thị tỷ lệ truyền tệp và trạng thái chờ máy chủ xác nhận lưu.
export default function UploadProgress({ percent }: { percent: number }) { // Nhận phần trăm từ lượt tải HTTP.
  return ( // Gom thanh tiến độ với thông báo đang xử lý.
    <div __id="pdf-upload-progress-panel" className="upload-status">{/* Chứa tiến độ tải PDF. */}
      <progress __id="pdf-upload-progress-bar" className="upload-progress" value={percent} max={100} aria-label="Tiến độ tải PDF" />{/* Hiển thị tỷ lệ byte đã gửi. */}
      <p __id="pdf-upload-progress-text" role="status">{percent === 100 ? 'Đang lưu PDF và thông tin trên máy chủ…' : 'Đang tải lên… ' + percent + '%'}</p>{/* Phân biệt truyền tệp và lưu dữ liệu. */}
    </div> // Kết thúc phần tiến độ.
  ) // Trả tiến độ hiện tại.
} // Kết thúc component tiến độ.
