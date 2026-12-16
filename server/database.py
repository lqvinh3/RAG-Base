from os import getenv  # Đọc cấu hình đường dẫn cơ sở dữ liệu.
from pathlib import Path  # Xác định thư mục ứng dụng từ vị trí mã nguồn.
from secrets import token_bytes  # Sinh khóa ký JWT ngẫu nhiên.

from sqlalchemy import URL, create_engine, event, inspect  # Kết nối SQLite và đọc cấu trúc bảng cũ.
from sqlalchemy.orm import sessionmaker  # Tạo phiên SQLAlchemy theo từng yêu cầu.

from model.base import Base  # Lấy metadata khai báo bảng.
from model.roles import Role, USER_ROLE_CHECK  # Dùng mặc định và ràng buộc role chung.
from ORM.ORM_user import User  # Đăng ký bảng user trước để chat có thể tham chiếu.
from ORM.ORM_chat import Chat  # Đăng ký bảng chat vào cùng metadata.
from ORM.ORM_fileUpload import FileUpload  # Đăng ký bảng PDF trước khi cập nhật SQLite.
from ORM.ORM_revokedSession import RevokedSession  # Đăng ký bảng thu hồi phiên trước khi cập nhật SQLite.
from model.timestamps import STAMP_LENGTH, utc_stamp  # Điền thời gian cho các bản ghi đã có.

SERVER_DIR = Path(__file__).resolve().parent  # Xác định thư mục server.
DB_PATH = Path(getenv("CHAT_DB_PATH", str(SERVER_DIR / "db" / "chat.sqlite3"))).resolve()  # Chọn tệp SQLite, có thể đổi cho kiểm thử.
engine = create_engine(URL.create("sqlite", database=str(DB_PATH)))  # Tạo bộ quản lý kết nối SQLite.
SessionLocal = sessionmaker(engine, expire_on_commit=False)  # Giữ dữ liệu vừa ghi để trả về API.


# Bật kiểm tra khóa ngoại cho từng kết nối SQLite.
@event.listens_for(engine, "connect")  # Chạy mỗi khi SQLAlchemy mở kết nối mới.
def enable_foreign_keys(connection, _record):  # Thiết lập ràng buộc tham chiếu trên kết nối.
    connection.execute("PRAGMA foreign_keys=ON")  # SQLite yêu cầu bật khóa ngoại trên từng kết nối.


# Tạo bảng từ mã ORM và chuẩn bị khóa JWT dùng qua các lần khởi động.
def initialize_database() -> bytes:  # Trả khóa bí mật để ứng dụng ký và đọc token.
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)  # Tạo thư mục chứa SQLite khi cần.
    key_path = DB_PATH.with_suffix(".jwt")  # Lưu khóa ký cạnh tệp SQLite.
    with engine.begin() as connection:  # Tạo các bảng trong một giao dịch.
        connection.exec_driver_sql("BEGIN IMMEDIATE")  # Khóa ghi để các tiến trình dùng cùng khóa JWT.
        app_tables = [User.__table__, Chat.__table__, FileUpload.__table__, RevokedSession.__table__]  # Đăng ký các bảng code first theo thứ tự khóa ngoại.
        Base.metadata.create_all(connection, tables=app_tables)  # Tạo các bảng còn thiếu từ ORM.
        user_columns = {column["name"] for column in inspect(connection).get_columns("user")}  # Kiểm tra cấu trúc của bảng đang có.
        if "role" not in user_columns:  # Nâng cấp cơ sở dữ liệu tạo trước khi có role.
            connection.exec_driver_sql(  # Thêm cột mà giữ nguyên tài khoản và dữ liệu chat.
                f"ALTER TABLE user ADD COLUMN role INTEGER NOT NULL DEFAULT {Role.customer.value} "  # Gán role khách hàng cho tài khoản cũ.
                f"CONSTRAINT ck_user_role CHECK ({USER_ROLE_CHECK})",  # Áp dụng cùng ràng buộc như bảng tạo mới.
            )  # Kết thúc nâng cấp bảng user.
        migrated_at = utc_stamp()  # Dùng thời điểm nâng cấp cho bản ghi cũ chưa có thời gian.
        for table in app_tables:  # Chỉ nâng cấp các bảng ứng dụng đã khai báo trong ORM.
            columns = {column["name"] for column in inspect(connection).get_columns(table.name)}  # Đọc các cột SQLite hiện tại.
            for name in ("creteAt", "updateAt"):  # Bổ sung từng cột nếu bản SQLite cũ chưa có.
                if name not in columns:  # Cho phép chạy lại nâng cấp an toàn.
                    connection.exec_driver_sql(  # Điền mặc định cho bản ghi đã tồn tại.
                        f'ALTER TABLE "{table.name}" ADD COLUMN "{name}" VARCHAR({STAMP_LENGTH}) NOT NULL DEFAULT \'{migrated_at}\''  # Dùng tên và thời gian do máy chủ tạo.
                    )  # Kết thúc cập nhật cột thời gian.
        if not key_path.exists():  # Chỉ sinh khóa trong lần chạy đầu tiên.
            pending_key = key_path.with_suffix(".jwt.tmp")  # Ghi vào tệp tạm trước khi công bố khóa.
            pending_key.touch(mode=0o600, exist_ok=True)  # Tạo tệp tạm chỉ cho chủ sở hữu trên hệ thống có hỗ trợ.
            pending_key.write_bytes(token_bytes(32))  # Sinh và ghi khóa ngẫu nhiên 256 bit.
            pending_key.replace(key_path)  # Đổi tên nguyên tử sau khi ghi đủ khóa.
        key = key_path.read_bytes()  # Đọc khóa hiện tại của cơ sở dữ liệu.
        if len(key) != 32:  # Phát hiện khóa đã bị hỏng hoặc bị sửa sai.
            raise RuntimeError("Tệp khóa JWT phải chứa đúng 32 byte.")  # Dừng khởi động thay vì ký với khóa lỗi.
        return key  # Dùng cùng một khóa giữa các lần khởi động.


# Cấp một phiên SQLite riêng cho từng yêu cầu FastAPI.
def get_db():  # Đóng phiên tự động khi yêu cầu kết thúc.
    with SessionLocal() as session:  # Mở phiên làm việc với SQLAlchemy.
        yield session  # Truyền phiên đang mở vào hàm xử lý.
