from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, Text  # Nhập kiểu cột và ràng buộc.
from sqlalchemy.orm import Mapped, mapped_column  # Nhập công cụ ánh xạ cột.

from constants.constants import CONSTANTS  # Dùng chung vai trò tin nhắn với API và RAG.
from model.base import Base  # Dùng chung lớp nền cho các bảng.
from model.timestamps import Timestamps  # Bổ sung thời điểm tạo và cập nhật.


class Chat(Timestamps, Base):  # Ánh xạ từng tin nhắn vào bảng chat.
    __tablename__ = "chat"  # Đặt tên bảng tin nhắn.
    __table_args__ = (  # Khai báo ràng buộc, chỉ mục và cách tăng ID.
        CheckConstraint(CONSTANTS.CHAT_ROLE_CHECK, name="ck_chat_role"),  # Chỉ chấp nhận hai vai trò.
        Index("ix_chat_user_id_id", "user_id", "id"),  # Tìm tin nhắn mới nhất theo tài khoản.
        Index("ix_chat_phien_chat_id", "phien_chat", "id"),  # Đọc tin nhắn theo từng phiên.
        {"schema": CONSTANTS.USER_CHAT_SCHEMA, "sqlite_autoincrement": True},  # Không tái sử dụng ID cũ.
    )  # Kết thúc khai báo bảng.

    id: Mapped[int] = mapped_column(primary_key=True)  # Khóa chính số tự tăng.
    user_id: Mapped[int] = mapped_column()  # Giữ ID chủ sở hữu vì bảng user nằm trong tệp SQLite khác.
    phien_chat: Mapped[int] = mapped_column(
        ForeignKey(f"{CONSTANTS.USER_CHAT_SCHEMA}.phien_chat.id", ondelete="CASCADE"),
    )  # Xóa tin nhắn cùng phiên khi người dùng xác nhận.
    role: Mapped[str] = mapped_column(String(4))  # Vai trò a.i hoặc user.
    text_chat: Mapped[str] = mapped_column(Text)  # Nội dung văn bản của tin nhắn.
    source_file_ids: Mapped[str | None] = mapped_column(Text)  # ID PDF dùng để kiểm tra lại quyền khi đọc lịch sử.
    archived_source_roles: Mapped[dict[str, str] | None] = mapped_column(JSON(none_as_null=True))  # Vai trò của các nguồn đã ghi vào lịch sử chat.
