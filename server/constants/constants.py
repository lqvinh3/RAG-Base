import json
import re
from enum import IntEnum, StrEnum
from itertools import product
from pathlib import Path
from types import SimpleNamespace


class Role(IntEnum):
    """Mã vai trò tài khoản dùng chung với client và SQLite."""

    admin = 1
    sale = 2
    customer = 3
    accounting = 4


class ChatRole(StrEnum):
    """Mã vai trò của tin nhắn đã lưu."""

    assistant = "a.i"
    user = "user"


class Constants:
    """Các tham số dùng chung của server."""

    __slots__ = ()

    # Vai trò tài khoản và vai trò tin nhắn.
    ROLE = Role
    ROLE_LABELS = {
        Role.admin: "Quản trị",
        Role.sale: "Bán hàng",
        Role.customer: "Khách hàng",
        Role.accounting: "Kế toán",
    }
    CHAT_ROLE = ChatRole
    ROLE_SEPARATOR = " | "
    USER_ROLE_CHECK = "role IN (" + ", ".join(str(role.value) for role in Role) + ")"
    CHAT_ROLE_CHECK = "role IN (" + ", ".join(repr(role.value) for role in ChatRole) + ")"

    # Đường dẫn ứng dụng và dữ liệu.
    SERVER_DIR = Path(__file__).resolve().parents[1]
    CLIENT_DIST_DIR = SERVER_DIR.parent / "client" / "dist"
    CHAT_DB_PATH = SERVER_DIR / "db" / "chat.sqlite3"
    CHAT_DB_PATH_ENV = "CHAT_DB_PATH"
    USER_CHAT_DB_NAME = "db_chat_user_{user_id}.sqlite3"
    USER_CHAT_SCHEMA = "account_chat"
    UPLOAD_FOLDER_NAME = "__USER_UPLOAD_PDF"
    UPLOAD_DIR = SERVER_DIR / UPLOAD_FOLDER_NAME
    VECTOR_PROCESS_DIR = SERVER_DIR / "create_vector_db_process"
    CHROMA_DIR = SERVER_DIR / "ChromaDB"
    CHROMA_DB_NAME = "chroma.sqlite3"
    KEY_CONFIG_PATH = SERVER_DIR / "key2.json"

    # Phiên đăng nhập và cấu hình truy cập API.
    ACCESS_SECONDS = 60 * 60
    REFRESH_SECONDS = 24 * 60 * 60
    REFRESH_COOKIE = "chat_refresh"
    COOKIE_PATH = "/api/auth"
    AUTH_HEADER = {"WWW-Authenticate": "Bearer"}
    JWT_ALGORITHM = "HS256"
    LOCAL_HOSTS = ("127.0.0.1", "localhost")
    ORIGINS = tuple(f"http://{host}:{port}" for host, port in product(LOCAL_HOSTS, (5173, 8000)))
    AUTH_PATHS = frozenset({f"{COOKIE_PATH}/register", f"{COOKIE_PATH}/login"})
    AUTH_PER_MINUTE = 10
    API_PER_MINUTE = 60
    CHAT_PER_ACCOUNT_PER_MINUTE = 8
    UPLOADS_PER_ACCOUNT_PER_MINUTE = 6
    VECTOR_JOBS_PER_ACCOUNT_PER_MINUTE = 6
    MAX_API_JSON_BYTES = 64 * 1024

    # Giới hạn đầu vào và định dạng dữ liệu lưu trong SQLite.
    PHONE_MIN_LENGTH = 8
    PHONE_MAX_LENGTH = 15
    PHONE_PATTERN = rf"^\+?[0-9]{{{PHONE_MIN_LENGTH},{PHONE_MAX_LENGTH}}}$"
    PASSWORD_MIN_LENGTH = 8
    PASSWORD_MAX_LENGTH = 128
    CHAT_TEXT_LIMIT = 2000
    CHAT_SESSION_NAME_LIMIT = 100
    DEFAULT_CHAT_SESSION_NAME = "Chưa có tên"
    LEGACY_CHAT_SESSION_NAME = "Lịch sử trước đây"
    CHAT_HISTORY_LIMIT = 100
    CHAT_CONTEXT_MAX_BYTES = 14_000  # Giới hạn byte JSON cho dữ liệu gửi model tổng hợp.
    CHAT_CONTEXT_HISTORY_BYTES = 4_200  # Dành phần còn lại cho trích đoạn PDF.
    CHAT_CONTEXT_RECENT_TURNS = 2
    CHAT_CONTEXT_RELEVANT_TURNS = 2
    CHAT_CONTEXT_MAX_PDF_CHUNKS = 100
    CHAT_PDF_RELEVANCE_MIN = 0.5  # Ngưỡng modelDecision1 chọn tiêu đề liên quan.
    CHAT_SEARCH_RANK_KEY = "search_rank"  # Dùng nội bộ để chọn đoạn theo độ liên quan.
    CHAT_CONTEXT_EXCERPT_CHARS = 1_400
    STAMP_LENGTH = 21
    STAMP_FORMAT = "%Y%m%d_%H_%M_%S_"

    # Thông số PDF và tên các tệp kết quả trong luồng vector.
    PDF_TYPE = "application/pdf"
    PDF_EXTENSION = ".pdf"
    PDF_NAME_MIN_LENGTH = 5
    PDF_NAME_MAX_LENGTH = 255
    MAX_PDF_MIB = 128
    MAX_PDF_BYTES = MAX_PDF_MIB * 1024 * 1024
    STORED_PDF_NAME = re.compile(r"[^/\\:\x00]+__U_([0-9]+)_[0-9]{8}(?:_[0-9]{2}){3}_[0-9]{3}\.pdf", re.IGNORECASE)
    PDF_INDENT_TOLERANCE = 10
    PDF_DPI = 150
    PDF_INK_THRESHOLD = 175
    INDENT_JSON = "step_01_pdf_indent.json"
    INDENT_PDF = "step_01_pdf_indent.pdf"
    INDENT_IMAGES_DIR = "test-phan-cum-pdf-image"
    EVALUATION_FILE = "step_02_eva.json"
    EVALUATION_EXAMPLE_LIMIT = 60
    STRUCTURE_PREFIX = "STEP_03_structure_PDF_"
    FLATTEN_OUTPUT_NAME = "step_04_flatten_json_to_store_vectorDB.json"
    PDF_HEADING_TYPES = ("van_ban", "phan", "chuong", "muc", "tieu_muc", "dieu")
    PDF_NODE_TYPES = (*PDF_HEADING_TYPES, "khoan", "diem", "doan_van", "khac")
    VECTOR_STEP_PERCENT = (0, 25, 50, 75, 80, 100)
    VECTOR_SAVED_FLAG = "isFinishSaveVtDB"
    VECTOR_FILE_ID_KEY = "fieldUpload_id"
    VECTOR_HIERARCHY_KEY = "hierarchy_text"
    VECTOR_HIERARCHY_VERSION = 2
    CHROMA_BATCH_SIZE = 500
    MAX_VECTOR_HITS = 6
    HEADING_DECISION_BATCH_SIZE = 64
    HEADING_RELEVANCE_MIN = 0.5

    # Tên trường model trong cấu hình và giới hạn gọi OpenRouter.
    CHAT_MODEL_FIELD = "model"
    IMAGE_MODEL_FIELD = "modelReadImage"
    EMBEDDING_MODEL_FIELD = "modelEmbedding"
    DECISION_MODEL_FIELD = "modelDecision1"
    MAX_OPENROUTER_REQUESTS = 20
    OPENROUTER_TIMEOUT_MS = 300_000
    OPENROUTER_SHORT_TIMEOUT_MS = 120_000
    CHAT_TIMEOUT_SECONDS = 45
    EMBEDDING_TIMEOUT_SECONDS = 30
    OPENROUTER_MAX_RETRIES = 1


    def getConfig_openrouter(self) -> SimpleNamespace:
        """Đọc toàn bộ key2.json thành object khi cần dùng OpenRouter."""
        config = json.loads(
            self.KEY_CONFIG_PATH.read_text(encoding="utf-8-sig"),
            object_hook=lambda fields: SimpleNamespace(**fields),
        )
        if not isinstance(config, SimpleNamespace):
            raise ValueError("key2.json cần chứa một đối tượng cấu hình.")

        # Chuẩn hóa URL và key đầu tiên mà app dùng để gọi API.
        try:
            config.baseUrl = config.baseUrl.strip().rstrip("/")
            config.keys[0].key = config.keys[0].key.strip()
        except (AttributeError, IndexError, TypeError):
            raise ValueError("key2.json cần có baseUrl và keys[0].key hợp lệ.") from None
        if not config.baseUrl or not config.keys[0].key:
            raise ValueError("key2.json cần có baseUrl và keys[0].key hợp lệ.")

        for field, value in vars(config).items():
            if field.startswith("model") and isinstance(value, str):
                setattr(config, field, value.strip())
        return config

    openrouter = property(getConfig_openrouter)


CONSTANTS = Constants()
