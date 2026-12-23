from os import getenv  # Đọc cấu hình đường dẫn cơ sở dữ liệu.
from pathlib import Path  # Xác định thư mục ứng dụng từ vị trí mã nguồn.
from secrets import token_bytes  # Sinh khóa ký JWT ngẫu nhiên.

from sqlalchemy import MetaData, Text, URL, create_engine, event, inspect  # Kết nối SQLite và đọc cấu trúc bảng cũ.
from sqlalchemy.engine import Connection
from sqlalchemy.orm import sessionmaker  # Tạo phiên SQLAlchemy theo từng yêu cầu.

from constants.constants import CONSTANTS  # Dùng đường dẫn và quy tắc vai trò chung.
from model.base import Base  # Lấy metadata khai báo bảng.
from ORM.ORM_user import User  # Đăng ký bảng user trước để chat có thể tham chiếu.
from ORM.ORM_chat import Chat  # Đăng ký bảng chat vào cùng metadata.
from ORM.ORM_fileUpload import FileUpload  # Đăng ký bảng PDF trước khi cập nhật SQLite.
from ORM.ORM_revokedSession import RevokedSession  # Đăng ký bảng thu hồi phiên trước khi cập nhật SQLite.
from model.timestamps import utc_stamp  # Điền thời gian cho các bản ghi đã có.

DB_PATH = Path(getenv(CONSTANTS.CHAT_DB_PATH_ENV, str(CONSTANTS.CHAT_DB_PATH))).resolve()  # Chọn tệp SQLite, có thể đổi cho kiểm thử.
engine = create_engine(URL.create("sqlite", database=str(DB_PATH)))  # Tạo bộ quản lý kết nối SQLite.
SessionLocal = sessionmaker(engine, expire_on_commit=False)  # Giữ dữ liệu vừa ghi để trả về API.


# Bật kiểm tra khóa ngoại cho từng kết nối SQLite.
@event.listens_for(engine, "connect")  # Chạy mỗi khi SQLAlchemy mở kết nối mới.
def enable_foreign_keys(connection, _record):  # Thiết lập ràng buộc tham chiếu trên kết nối.
    connection.execute("PRAGMA foreign_keys=ON")  # SQLite yêu cầu bật khóa ngoại trên từng kết nối.


def _migrate_user_role(connection: Connection) -> None:
    """Chuyển cột role số nguyên cũ sang TEXT từ định nghĩa ORM."""
    columns = {column["name"]: column["type"] for column in inspect(connection).get_columns("user")}
    if isinstance(columns.get("role"), Text):
        return

    default_role = str(CONSTANTS.ROLE.customer.value)
    if "role" not in columns:
        connection.exec_driver_sql(f"ALTER TABLE user ADD COLUMN role TEXT NOT NULL DEFAULT '{default_role}'")
        return

    # Giữ mốc ID từng cấp và các index hoặc trigger riêng của bảng cũ.
    sequence = connection.exec_driver_sql("SELECT seq FROM sqlite_sequence WHERE name = 'user'").scalar()
    schema_objects = connection.exec_driver_sql("""
        SELECT sql FROM sqlite_schema
        WHERE tbl_name = 'user' AND type IN ('index', 'trigger') AND sql IS NOT NULL
    """).scalars().all()

    # Tạo bảng theo ORM, sao chép cả khóa chính rồi thay bảng trong cùng giao dịch.
    User.__table__.to_metadata(MetaData(), name="user_roles_new").create(connection)
    connection.exec_driver_sql("""
        INSERT INTO user_roles_new (id, phone, pass, role, creteAt, updateAt)
        SELECT id, phone, pass, CAST(COALESCE(role, ?) AS TEXT), creteAt, updateAt FROM user
    """, (default_role,))
    connection.exec_driver_sql("DROP TABLE user")
    connection.exec_driver_sql("ALTER TABLE user_roles_new RENAME TO user")
    for statement in schema_objects:
        connection.exec_driver_sql(statement)

    if sequence is not None:
        # Mốc tăng tự động còn dùng được khi các ID cuối đã bị xóa.
        connection.exec_driver_sql(
            "INSERT INTO sqlite_sequence (name, seq) SELECT 'user', ? WHERE NOT EXISTS "
            "(SELECT 1 FROM sqlite_sequence WHERE name = 'user')",
            (sequence,),
        )
        connection.exec_driver_sql("UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = 'user'", (sequence,))
    if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
        raise RuntimeError("Không thể chuyển role vì cơ sở dữ liệu có tham chiếu không hợp lệ.")


def _apply_schema(connection: Connection) -> None:
    """Tạo bảng code first và nâng cấp dữ liệu của các phiên bản cũ."""
    app_tables = [User.__table__, Chat.__table__, FileUpload.__table__, RevokedSession.__table__]
    Base.metadata.create_all(connection, tables=app_tables)
    migrated_at = utc_stamp()
    for table in app_tables:
        columns = {column["name"] for column in inspect(connection).get_columns(table.name)}
        for name in ("creteAt", "updateAt"):
            if name not in columns:
                connection.exec_driver_sql(
                    f"""ALTER TABLE "{table.name}" ADD COLUMN "{name}" VARCHAR({CONSTANTS.STAMP_LENGTH})
                        NOT NULL DEFAULT '{migrated_at}'"""
                )
    _migrate_user_role(connection)
    chat_columns = {column["name"] for column in inspect(connection).get_columns("chat")}
    if "source_file_ids" not in chat_columns:
        connection.exec_driver_sql("ALTER TABLE chat ADD COLUMN source_file_ids TEXT")
    if "archived_source_roles" not in chat_columns:
        connection.exec_driver_sql("ALTER TABLE chat ADD COLUMN archived_source_roles JSON")
    file_columns = {column["name"] for column in inspect(connection).get_columns("fileUpload")}
    if "role" not in file_columns:
        connection.exec_driver_sql("ALTER TABLE fileUpload ADD COLUMN role TEXT NOT NULL DEFAULT ''")
    if "deletion_segment_ids" not in file_columns:
        connection.exec_driver_sql("ALTER TABLE fileUpload ADD COLUMN deletion_segment_ids JSON")


# Tạo bảng từ mã ORM và chuẩn bị khóa JWT dùng qua các lần khởi động.
def initialize_database() -> bytes:
    """Nâng cấp SQLite trong một giao dịch và trả khóa JWT đã lưu."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    key_path = DB_PATH.with_suffix(".jwt")
    with engine.connect() as connection:
        # SQLite yêu cầu tắt khóa ngoại trước giao dịch để thay bảng user.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
        try:
            with connection.begin():
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                _apply_schema(connection)
                if not key_path.exists():
                    pending_key = key_path.with_suffix(".jwt.tmp")
                    pending_key.touch(mode=0o600, exist_ok=True)
                    pending_key.write_bytes(token_bytes(32))
                    pending_key.replace(key_path)
                key = key_path.read_bytes()
                if len(key) != 32:
                    raise RuntimeError("Tệp khóa JWT phải chứa đúng 32 byte.")
                return key
        finally:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")


# Cấp một phiên SQLite riêng cho từng yêu cầu FastAPI.
def get_db():  # Đóng phiên tự động khi yêu cầu kết thúc.
    with SessionLocal() as session:  # Mở phiên làm việc với SQLAlchemy.
        yield session  # Truyền phiên đang mở vào hàm xử lý.
