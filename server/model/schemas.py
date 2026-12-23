from typing import Annotated, Literal  # Nhập các kiểu cần giới hạn giá trị.

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator  # Nhập các công cụ kiểm tra dữ liệu.

from constants.constants import CONSTANTS, ChatRole, Role  # Dùng chung mã vai trò và giới hạn đầu vào.
from model.roles import parse_roles


def require_role_number(value: object) -> object:
    """Chỉ chấp nhận mã role là số nguyên trong JSON."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError("Vai trò phải là mã số nguyên.")
    return value


RoleCode = Annotated[Role, BeforeValidator(require_role_number)]


class RoleSelection(BaseModel):
    """Các role được chọn trong modal."""

    roles: list[RoleCode] = Field(max_length=len(Role))


class Credentials(BaseModel):  # Kiểm tra dữ liệu đăng ký và đăng nhập.
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=CONSTANTS.PHONE_PATTERN)]  # Số có 8 đến 15 chữ số, có thể bắt đầu bằng dấu cộng.
    password: str = Field(min_length=CONSTANTS.PASSWORD_MIN_LENGTH, max_length=CONSTANTS.PASSWORD_MAX_LENGTH)  # Giới hạn độ dài mật khẩu.


class Registration(Credentials):  # Bổ sung vai trò cho yêu cầu đăng ký.
    role: RoleCode = CONSTANTS.ROLE.customer  # Mặc định khách hàng khi đăng ký.


class SessionToken(BaseModel):  # Trả access token và thông tin tài khoản cho React.
    access_token: str  # JWT dùng để gọi API chat.
    expires_in: int  # Thời hạn access token tính bằng giây.
    token_type: Literal["bearer"] = "bearer"  # Kiểu xác thực trong header.
    phone: str  # Số điện thoại của tài khoản đang đăng nhập.
    role: Role | None  # Vai trò đầu tiên cho các client cũ.
    roles: list[Role]  # Các vai trò hiện tại của tài khoản.
    available_roles: list[Role]  # Lựa chọn checkbox từ enum server.


class ChatInput(BaseModel):  # Kiểm tra tin nhắn mới trước khi ghi vào SQLite.
    text_chat: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CONSTANTS.CHAT_TEXT_LIMIT)]  # Cắt khoảng trắng và giới hạn nội dung.


class ChatSessionName(BaseModel):
    """Kiểm tra tên phiên được nhập từ giao diện."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CONSTANTS.CHAT_SESSION_NAME_LIMIT)]


class ChatSessionRead(BaseModel):
    """Trả thông tin cần hiển thị trong danh sách phiên."""

    model_config = ConfigDict(from_attributes=True)
    id: int
    code: int
    name: str
    creteAt: str
    turn_count: int = 0  # Tổng số câu hỏi đã lưu trong phiên.


class ChatMessage(BaseModel):  # Định dạng một tin nhắn trả về client.
    model_config = ConfigDict(from_attributes=True)  # Đọc các trường trực tiếp từ đối tượng SQLAlchemy.
    id: int  # Mã tin nhắn.
    user_id: int  # Mã người dùng sở hữu tin nhắn.
    phien_chat: int  # Khóa của phiên chứa tin nhắn.
    role: ChatRole  # Vai trò xuất hiện trong cuộc trò chuyện.
    text_chat: str  # Nội dung được hiển thị dưới dạng văn bản.
    citation_order: dict[str, dict[str, int]] = Field(default_factory=dict)  # Vị trí các mục trích dẫn trong Step 04.
    session_turn_count: int | None = None  # Gửi cùng tin nhắn cuối để đồng bộ bộ đếm.


class FileUploadRead(BaseModel):  # Phản hồi cho danh sách và tệp vừa tải thành công.
    model_config = ConfigDict(from_attributes=True)  # Đọc dữ liệu đã lưu từ đối tượng ORM.
    id: int  # Mã dùng để mở PDF đã lưu.
    fileName: str  # Tên gốc không gồm đuôi tệp.
    extention: str  # Đuôi tệp để ghép lại tên hiển thị.
    pages: int  # Số trang mà máy chủ đã xác minh.
    dung_luong: int  # Dung lượng thực tế tính bằng byte.
    creteAt: str  # Thời điểm lưu để hiển thị dưới thông tin tệp.
    updateAt: str  # Thời điểm sửa thông tin gần nhất.
    roles: list[Role] = Field(validation_alias="role")  # Đọc từ cột role dạng text.
    deletionPending: bool = Field(validation_alias="deletion_pending")  # Chờ dọn xong trước khi bỏ PDF khỏi danh sách.

    @field_validator("roles", mode="before")
    @classmethod
    def read_stored_roles(cls, value: str) -> list[Role]:
        """Đọc các mã role của PDF trước khi trả JSON."""
        return parse_roles(value)


class CreateVectorDb(BaseModel):
    """Tên tệp và số trang gốc mà người dùng đã đánh dấu X."""
    fileName: str = Field(min_length=CONSTANTS.PDF_NAME_MIN_LENGTH, max_length=CONSTANTS.PDF_NAME_MAX_LENGTH)
    excludedPages: list[Annotated[int, Field(strict=True, ge=1)]]


class VectorDbJob(BaseModel):
    """Tiến độ xử lý được trả về cho đúng người sở hữu PDF."""
    fileId: int
    status: Literal["queued", "running", "paused", "completed", "failed"]
    completedStep: int
    percent: int
    message: str
    savedChunks: int | None = None
    totalChunks: int | None = None
