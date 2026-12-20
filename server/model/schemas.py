from typing import Annotated, Literal  # Nhập các kiểu cần giới hạn giá trị.

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator  # Nhập các công cụ kiểm tra dữ liệu.

from model.roles import Role  # Dùng các mã role chung.


class Credentials(BaseModel):  # Kiểm tra dữ liệu đăng ký và đăng nhập.
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{8,15}$")]  # Số có 8 đến 15 chữ số, có thể bắt đầu bằng dấu cộng.
    password: str = Field(min_length=8, max_length=128)  # Giới hạn độ dài mật khẩu.


class Registration(Credentials):  # Bổ sung vai trò cho yêu cầu đăng ký.
    role: Role = Role.customer  # Giữ mặc định khách hàng cho các client cũ.

    # Chỉ chấp nhận mã role là số nguyên trong dữ liệu gửi lên.
    @field_validator("role", mode="before")  # Kiểm tra kiểu trước khi Pydantic đối chiếu enum.
    @classmethod  # Định nghĩa bộ kiểm tra dùng chung cho lớp đăng ký.
    def require_role_number(cls, value: object) -> object:  # Loại chuỗi, số thực và giá trị đúng sai.
        if not isinstance(value, int) or isinstance(value, bool):  # Kiểm tra đúng kiểu số nguyên của JSON.
            raise ValueError("Vai trò phải là mã số nguyên.")  # Báo lỗi để API trả trạng thái 422.
        return value  # Để Pydantic đối chiếu mã với enum Role.


class SessionToken(BaseModel):  # Trả access token và thông tin tài khoản cho React.
    access_token: str  # JWT dùng để gọi API chat.
    expires_in: int  # Thời hạn access token tính bằng giây.
    token_type: Literal["bearer"] = "bearer"  # Kiểu xác thực trong header.
    phone: str  # Số điện thoại của tài khoản đang đăng nhập.
    role: Role  # Mã vai trò hiện tại được đọc từ tài khoản.


class ChatInput(BaseModel):  # Kiểm tra tin nhắn mới trước khi ghi vào SQLite.
    text_chat: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]  # Cắt khoảng trắng và giới hạn nội dung.


class ChatMessage(BaseModel):  # Định dạng một tin nhắn trả về client.
    model_config = ConfigDict(from_attributes=True)  # Đọc các trường trực tiếp từ đối tượng SQLAlchemy.
    id: int  # Mã tin nhắn.
    user_id: int  # Mã người dùng sở hữu tin nhắn.
    role: Literal["a.i", "user"]  # Vai trò xuất hiện trong cuộc trò chuyện.
    text_chat: str  # Nội dung được hiển thị dưới dạng văn bản.


class FileUploadRead(BaseModel):  # Phản hồi cho danh sách và tệp vừa tải thành công.
    model_config = ConfigDict(from_attributes=True)  # Đọc dữ liệu đã lưu từ đối tượng ORM.
    id: int  # Mã dùng để mở PDF đã lưu.
    fileName: str  # Tên gốc không gồm đuôi tệp.
    extention: str  # Đuôi tệp để ghép lại tên hiển thị.
    pages: int  # Số trang mà máy chủ đã xác minh.
    dung_luong: int  # Dung lượng thực tế tính bằng byte.
    creteAt: str  # Thời điểm lưu để hiển thị dưới thông tin tệp.
    updateAt: str  # Thời điểm sửa thông tin gần nhất.


class CreateVectorDb(BaseModel):
    """Tên tệp và số trang gốc mà người dùng đã đánh dấu X."""
    fileName: str = Field(min_length=5, max_length=255)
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
