from os import getenv  # Đọc cấu hình đường dẫn cơ sở dữ liệu.
from pathlib import Path  # Xác định thư mục ứng dụng từ vị trí mã nguồn.
from secrets import token_bytes  # Sinh khóa ký JWT ngẫu nhiên.

from sqlalchemy import MetaData, Text, URL, create_engine, event, inspect, select, update  # Kết nối SQLite và đọc cấu trúc bảng cũ.
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, sessionmaker  # Tạo phiên SQLAlchemy theo từng yêu cầu.
from sqlalchemy.pool import NullPool  # Đóng kết nối cùng tệp chat gắn vào khi kết thúc yêu cầu.

from constants.constants import CONSTANTS  # Dùng đường dẫn và quy tắc vai trò chung.
from model.base import Base  # Lấy metadata khai báo bảng.
from ORM.ORM_user import User  # Đăng ký bảng tài khoản trong SQLite chính.
from ORM.ORM_chat import Chat  # Dùng ORM để tạo bảng trong từng SQLite chat.
from ORM.ORM_phien_chat import ChatSession  # Khai báo phiên trong SQLite riêng.
from ORM.ORM_fileUpload import FileUpload  # Đăng ký bảng PDF trước khi cập nhật SQLite.
from ORM.ORM_revokedSession import RevokedSession  # Đăng ký bảng thu hồi phiên trước khi cập nhật SQLite.
from model.timestamps import utc_stamp  # Điền thời gian cho các bản ghi đã có.

DB_PATH = Path(getenv(CONSTANTS.CHAT_DB_PATH_ENV, str(CONSTANTS.CHAT_DB_PATH))).resolve()  # Chọn tệp SQLite, có thể đổi cho kiểm thử.
engine = create_engine(URL.create("sqlite", database=str(DB_PATH)), poolclass=NullPool)  # Mỗi yêu cầu có kết nối riêng.
SessionLocal = sessionmaker(engine, expire_on_commit=False)  # Giữ dữ liệu vừa ghi để trả về API.


# Bật kiểm tra khóa ngoại cho từng kết nối SQLite.
@event.listens_for(engine, "connect")  # Chạy mỗi khi SQLAlchemy mở kết nối mới.
def enable_foreign_keys(connection, _record):  # Thiết lập ràng buộc tham chiếu trên kết nối.
    connection.execute("PRAGMA foreign_keys=ON")  # SQLite yêu cầu bật khóa ngoại trên từng kết nối.


def _user_chat_path(user_id: int) -> Path:
    """Tạo đường dẫn từ ID tài khoản do server cấp."""
    filename = CONSTANTS.USER_CHAT_DB_NAME.format(user_id=user_id)
    path = DB_PATH.parent / filename
    if path.is_symlink() or path.resolve() != path:
        raise OSError("Đường dẫn tệp chat không hợp lệ.")
    return path


def attach_user_chat(db: Session, user: User, *, create: bool = False) -> None:
    """Gắn SQLite riêng vào kết nối của yêu cầu hiện tại."""
    path = _user_chat_path(user.id)
    if not create and (user.db_chat_name != path.name or not path.is_file()):
        raise OSError("Không tìm thấy SQLite chat của tài khoản.")

    # Dùng cùng kết nối để các thao tác về quyền PDF và lịch sử chia sẻ giao dịch.
    connection = db.connection()
    connection.exec_driver_sql(f"ATTACH DATABASE ? AS {CONSTANTS.USER_CHAT_SCHEMA}", (str(path),))
    if create:
        Base.metadata.create_all(connection, tables=[ChatSession.__table__, Chat.__table__])
        if db.scalar(select(Chat.id).limit(1)) is not None or db.scalar(select(ChatSession.id).limit(1)) is not None:
            raise RuntimeError("Tệp chat của tài khoản mới đã có dữ liệu.")
        user.db_chat_name = path.name


def _legacy_session_id(db: Connection, created_at: str) -> int:
    """Tạo phiên gom lịch sử cũ và dùng lại phiên đó nếu phải chạy lại."""
    existing = db.scalar(select(ChatSession.id).where(ChatSession.code == 1))
    if existing is not None:
        return existing
    result = db.execute(ChatSession.__table__.insert().values(
        code=1, name=CONSTANTS.LEGACY_CHAT_SESSION_NAME, creteAt=created_at, updateAt=created_at,
    ))
    return result.inserted_primary_key[0]


def _upgrade_chat_file(db: Connection) -> None:
    """Tạo bảng phiên và gắn toàn bộ tin nhắn cũ vào phiên lịch sử."""
    schema = inspect(db)
    ChatSession.__table__.create(db, checkfirst=True)
    if not schema.has_table("chat"):
        Chat.__table__.create(db)
        return
    if any(col["name"] == "phien_chat" for col in schema.get_columns("chat")):
        return

    # Dùng ORM dựng lại bảng để cột phiên luôn có khóa ngoại và không được rỗng.
    first_stamp = db.exec_driver_sql("SELECT MIN(creteAt) FROM chat").scalar()
    sequence = db.exec_driver_sql("SELECT seq FROM sqlite_sequence WHERE name = 'chat'").scalar()
    old_fields = ", ".join(f'"{col.name}"' for col in Chat.__table__.columns if col.name != "phien_chat")
    db.exec_driver_sql("ALTER TABLE chat RENAME TO chat_before_sessions")
    db.exec_driver_sql("DROP INDEX IF EXISTS ix_chat_user_id_id")  # Chỉ mục cùng tên sẽ được ORM tạo lại.
    Chat.__table__.create(db)
    if first_stamp is not None:
        session_id = _legacy_session_id(db, first_stamp)
        db.exec_driver_sql(
            f"INSERT INTO chat ({old_fields}, phien_chat) SELECT {old_fields}, ? FROM chat_before_sessions",
            (session_id,),
        )
    db.exec_driver_sql("DROP TABLE chat_before_sessions")
    if sequence is not None:
        # Giữ mốc tự tăng ngay cả khi tin nhắn cuối đã bị xóa.
        db.exec_driver_sql(
            "INSERT INTO sqlite_sequence (name, seq) SELECT 'chat', ? "
            "WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'chat')", (sequence,),
        )
        db.exec_driver_sql("UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = 'chat'", (sequence,))


def _copy_legacy_chat(
    connection: Connection, path: Path, user_id: int, legacy_columns: set[str], migrated_at: str,
) -> None:
    """Tạo bảng chat từ ORM, giữ nguyên ID, thời gian và thông tin trích dẫn cũ."""
    target_engine = create_engine(URL.create("sqlite", database=str(path)), poolclass=NullPool)
    try:
        with target_engine.begin() as target:
            target = target.execution_options(schema_translate_map={CONSTANTS.USER_CHAT_SCHEMA: None})
            target.exec_driver_sql("PRAGMA foreign_keys=ON")
            target.exec_driver_sql("BEGIN IMMEDIATE")  # Không để lại nửa bảng nếu việc nâng cấp bị gián đoạn.
            _upgrade_chat_file(target)
            if not legacy_columns:
                return

            # Dùng giá trị mặc định khi dữ liệu cũ chưa có cột thời gian hoặc trích dẫn.
            columns = [column.name for column in Chat.__table__.columns if column.name != "phien_chat"]
            selection = ", ".join(f'"{name}"' if name in legacy_columns else "?" for name in columns)
            defaults = [migrated_at if name in {"creteAt", "updateAt"} else None for name in columns if name not in legacy_columns]
            messages = connection.exec_driver_sql(
                f"SELECT {selection} FROM main.chat WHERE user_id = ? ORDER BY id", (*defaults, user_id),
            ).fetchall()
            if not messages:
                return

            created_index = columns.index("creteAt")
            session_id = _legacy_session_id(target, min(message[created_index] for message in messages))

            # Lần chạy lại đối chiếu theo ID để tránh nhân bản hoặc ghi đè tin nhắn khác.
            fields = ", ".join(f'"{name}"' for name in columns)
            parameters = ", ".join("?" for _ in columns)
            result = target.exec_driver_sql(
                f"INSERT INTO chat ({fields}, phien_chat) VALUES ({parameters}, ?) ON CONFLICT(id) DO NOTHING",
                [(*message, session_id) for message in messages],
            )
            if result.rowcount != len(messages):
                saved = {row.id: row for row in target.exec_driver_sql(f"SELECT {fields}, phien_chat FROM chat")}
                compare = [index for index, name in enumerate(columns) if name in legacy_columns]
                for message in messages:
                    stored = saved[message.id]
                    if stored.phien_chat != session_id or any(stored[index] != message[index] for index in compare):
                        raise RuntimeError(f"Tệp {path.name} có tin nhắn không khớp dữ liệu cũ.")
    finally:
        target_engine.dispose()


def _migrate_user_chat(connection: Connection, migrated_at: str) -> None:
    """Chuyển lịch sử theo tài khoản trước khi bỏ bảng chat trong SQLite chính."""
    schema = inspect(connection)
    has_legacy = schema.has_table("chat", schema="main")
    legacy_columns = {column["name"] for column in schema.get_columns("chat", schema="main")} if has_legacy else set()
    accounts = select(User.id, User.db_chat_name)
    if has_legacy:
        # Giữ bảng cũ nếu dữ liệu có tin nhắn không xác định được tài khoản.
        orphan = connection.exec_driver_sql(
            "SELECT 1 FROM main.chat AS c LEFT JOIN main.user AS u ON c.user_id = u.id WHERE u.id IS NULL LIMIT 1",
        ).first()
        if orphan:
            raise RuntimeError("Bảng chat cũ có tin nhắn không xác định được tài khoản.")

    # Giữ giao dịch SQLite chính cho đến khi mọi tệp riêng đều đã ghi thành công.
    for user_id, current_name in connection.execute(accounts).all():
        path = _user_chat_path(user_id)
        if current_name and current_name != path.name:
            raise RuntimeError(f"Tên tệp SQLite chat không hợp lệ cho tài khoản {user_id}.")
        if current_name and not has_legacy and not path.is_file():
            continue  # Giữ dấu vết tệp bị thiếu để ứng dụng báo lỗi khi mở lịch sử.
        _copy_legacy_chat(connection, path, user_id, legacy_columns, migrated_at)
        if current_name != path.name:
            connection.execute(
                update(User).where(User.id == user_id).values(db_chat_name=path.name, updateAt=User.updateAt),
            )  # Giữ mốc cập nhật tài khoản khi chỉ chuyển nơi lưu chat.

    if has_legacy:
        connection.exec_driver_sql("DROP TABLE main.chat")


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
        INSERT INTO user_roles_new (id, phone, pass, role, db_chat_name, creteAt, updateAt)
        SELECT id, phone, pass, CAST(COALESCE(role, ?) AS TEXT), db_chat_name, creteAt, updateAt FROM user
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
    app_tables = [User.__table__, FileUpload.__table__, RevokedSession.__table__]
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
    user_columns = {column["name"] for column in inspect(connection).get_columns("user")}
    if "db_chat_name" not in user_columns:
        connection.exec_driver_sql("ALTER TABLE user ADD COLUMN db_chat_name TEXT NOT NULL DEFAULT ''")
    _migrate_user_role(connection)
    _migrate_user_chat(connection, migrated_at)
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
    with engine.connect() as connection, SessionLocal(bind=connection) as session:
        # Giữ cùng kết nối khi lưu hoặc bắt đầu giao dịch mới để tệp chat vẫn được gắn.
        yield session
