from sqlalchemy import CheckConstraint, String  # Nhập kiểu chuỗi và ràng buộc cho SQLite.
from sqlalchemy.orm import Mapped, mapped_column  # Nhập công cụ ánh xạ cột.

from model.base import Base  # Dùng chung lớp nền cho các bảng.
from model.roles import Role, USER_ROLE_CHECK  # Dùng cùng mã role với API và bản nâng cấp SQLite.
from model.timestamps import Timestamps  # Bổ sung thời điểm tạo và cập nhật.


class User(Timestamps, Base):  # Ánh xạ người dùng vào bảng user.
    __tablename__ = "user"  # Đặt tên bảng người dùng.
    __table_args__ = (  # Thiết lập ràng buộc và cách tăng ID của bảng.
        CheckConstraint(USER_ROLE_CHECK, name="ck_user_role"),  # Chỉ lưu các mã role đã khai báo.
        {"sqlite_autoincrement": True},  # Không tái sử dụng ID cũ.
    )  # Kết thúc thiết lập bảng.

    id: Mapped[int] = mapped_column(primary_key=True)  # Khóa chính số tự tăng.
    phone: Mapped[str] = mapped_column(String(15), unique=True)  # Số điện thoại duy nhất.
    password_hash: Mapped[str] = mapped_column("pass", String(255))  # Cột pass chứa mật khẩu đã băm.
    role: Mapped[int] = mapped_column(server_default=str(Role.customer.value))  # Mặc định người dùng là khách hàng.
