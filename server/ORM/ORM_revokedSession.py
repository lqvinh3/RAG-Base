from sqlalchemy import String  # Định nghĩa dữ liệu nhận diện phiên.
from sqlalchemy.orm import Mapped, mapped_column  # Ánh xạ cột vào SQLite.

from model.base import Base  # Dùng chung metadata với các bảng ứng dụng.
from model.timestamps import Timestamps  # Giữ hai cột thời gian theo quy ước dự án.


class RevokedSession(Timestamps, Base):  # Giữ mã của các phiên đã đăng xuất.
    __tablename__ = "revokedSession"  # Đặt tên bảng thu hồi phiên.
    __table_args__ = {"sqlite_autoincrement": True}  # Dùng khóa chính số tự tăng.

    id: Mapped[int] = mapped_column(primary_key=True)  # Khóa chính tự tăng.
    sessionID: Mapped[str] = mapped_column(String(32), unique=True)  # Lưu mã phiên được ký trong JWT.
    expiresAt: Mapped[int] = mapped_column(index=True)  # Dọn bản ghi sau khi mọi token của phiên đã hết hạn.
