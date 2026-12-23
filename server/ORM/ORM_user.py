from sqlalchemy import String, Text  # Nhập kiểu chuỗi và ràng buộc cho SQLite.
from sqlalchemy.orm import Mapped, mapped_column  # Nhập công cụ ánh xạ cột.

from constants.constants import CONSTANTS  # Dùng mã vai trò và giới hạn số điện thoại chung.
from model.base import Base  # Dùng chung lớp nền cho các bảng.
from model.timestamps import Timestamps  # Bổ sung thời điểm tạo và cập nhật.


class User(Timestamps, Base):  # Ánh xạ người dùng vào bảng user.
    __tablename__ = "user"  # Đặt tên bảng người dùng.
    __table_args__ = {"sqlite_autoincrement": True}  # Không tái sử dụng ID cũ.

    id: Mapped[int] = mapped_column(primary_key=True)  # Khóa chính số tự tăng.
    phone: Mapped[str] = mapped_column(String(CONSTANTS.PHONE_MAX_LENGTH), unique=True)  # Số điện thoại duy nhất.
    password_hash: Mapped[str] = mapped_column("pass", String(255))  # Cột pass chứa mật khẩu đã băm.
    role: Mapped[str] = mapped_column(Text, server_default=str(CONSTANTS.ROLE.customer.value))  # Lưu nhiều mã role, ví dụ 1 | 2.
    db_chat_name: Mapped[str] = mapped_column(Text, server_default="")  # Tên tệp SQLite riêng của tài khoản.
