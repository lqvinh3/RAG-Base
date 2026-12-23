from sqlalchemy import String  # Lưu tên phiên trong SQLite của tài khoản.
from sqlalchemy.orm import Mapped, mapped_column

from constants.constants import CONSTANTS
from model.base import Base
from model.timestamps import Timestamps


class ChatSession(Timestamps, Base):
    """Lưu phiên và mã hiển thị riêng trong tệp chat của tài khoản."""

    __tablename__ = "phien_chat"
    __table_args__ = {"schema": CONSTANTS.USER_CHAT_SCHEMA, "sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)  # Khóa cố định để mở đúng phiên.
    code: Mapped[int] = mapped_column(unique=True)  # Mã ngắn hiển thị bên dưới tên phiên.
    name: Mapped[str] = mapped_column(String(CONSTANTS.CHAT_SESSION_NAME_LIMIT))  # Tên người dùng có thể sửa.
