from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, Text  # Nhập công cụ khai báo cột và ràng buộc.
from sqlalchemy.orm import Mapped, mapped_column  # Khai báo cách ánh xạ vào SQLite.

from model.base import Base  # Dùng chung lớp nền với các bảng ứng dụng.
from model.timestamps import Timestamps  # Dùng chung hai cột thời gian.


class FileUpload(Timestamps, Base):  # Ánh xạ tệp PDF thuộc một người dùng.
    __tablename__ = "fileUpload"  # Đặt tên bảng theo yêu cầu.
    __table_args__ = (  # Thêm chỉ mục và ràng buộc cho dữ liệu tải lên.
        Index("ix_fileUpload_userID_id", "userID", "id"),  # Tìm danh sách tệp theo tài khoản và thứ tự.
        CheckConstraint("pages > 0 AND dung_luong > 0", name="ck_fileUpload_pdf_info"),  # Chỉ lưu PDF có dung lượng và số trang hợp lệ.
        {"sqlite_autoincrement": True},  # Dùng ID tự tăng của SQLite.
    )  # Kết thúc cấu hình bảng.

    id: Mapped[int] = mapped_column(primary_key=True)  # Khóa chính số tự tăng.
    userID: Mapped[int] = mapped_column(ForeignKey("user.id"))  # Tài khoản sở hữu tệp.
    pathFile: Mapped[str] = mapped_column(String(255))  # Đường dẫn lưu PDF tính từ thư mục server.
    pages: Mapped[int]  # Số trang do máy chủ đọc từ nội dung PDF.
    fileName: Mapped[str] = mapped_column(String(251))  # Tên gốc của tệp không gồm đuôi.
    fileNameStore: Mapped[str] = mapped_column(String(160), unique=True)  # Tên đã được làm an toàn khi ghi lên máy.
    extention: Mapped[str] = mapped_column(String(4))  # Đuôi tệp PDF gồm dấu chấm.
    dung_luong: Mapped[int]  # Dung lượng thực tế tính bằng byte.
    role: Mapped[str] = mapped_column(Text, server_default="")  # PDF mới có danh sách role trống.
    deletion_segment_ids: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))  # Giữ các chỉ mục cần dọn để có thể thử lại.

    @property
    def deletion_pending(self) -> bool:
        """Nhận biết yêu cầu xóa chưa hoàn tất."""
        return self.deletion_segment_ids is not None
