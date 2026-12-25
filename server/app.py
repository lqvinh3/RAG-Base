from collections.abc import AsyncIterator  # Khai báo kiểu cho vòng đời FastAPI.
from contextlib import asynccontextmanager  # Chuẩn bị cơ sở dữ liệu khi ứng dụng khởi động.
from mimetypes import add_type  # Khai báo kiểu JavaScript module cho worker PDF.
from sqlite3 import Error as SQLiteError
from sqlite3 import SQLITE_CONSTRAINT_FOREIGNKEY, SQLITE_CONSTRAINT_UNIQUE  # Phân biệt lỗi trùng số điện thoại với lỗi SQLite khác.
from typing import Annotated  # Khai báo tham số xác thực và cookie.

from chromadb.errors import ChromaError  # Nhận lỗi tra cứu kho PDF.
from fastapi import Cookie, FastAPI, HTTPException, Query, Request, Response  # Nhập các cấu phần của API.
from fastapi.exception_handlers import http_exception_handler  # Giữ phản hồi chuẩn cho các lỗi HTTP.
from fastapi.exceptions import RequestValidationError  # Xử lý lỗi nhập liệu mà không trả dữ liệu nhạy cảm.
from fastapi.middleware.cors import CORSMiddleware  # Chỉ cấp CORS cho các nguồn React cục bộ.
from fastapi.responses import FileResponse, JSONResponse  # Trả lỗi API và điểm vào của React.
from fastapi.staticfiles import StaticFiles  # Phục vụ bản React đã đóng gói.
from openai import APIError  # Nhận lỗi OpenRouter qua LangChain.
from secure.middleware import SecureASGIMiddleware  # Áp dụng các header cho phản hồi API và trang web.
from sqlalchemy import delete, func, select  # Dùng truy vấn SQLAlchemy có tham số.
from sqlalchemy.exc import IntegrityError, SQLAlchemyError  # Bắt lỗi ràng buộc và truy vấn dữ liệu.
from starlette.exceptions import HTTPException as StarletteHTTPException  # Nhận lỗi không tìm thấy từ máy chủ tệp tĩnh.
from starlette.middleware.trustedhost import TrustedHostMiddleware  # Kiểm tra Host của yêu cầu.

from auth import AuthenticatedUser, DbSession  # Dùng kiểu xác thực và phiên SQLite.
from auth import access_session, dummy_hash, password_hasher, revoke_session, start_session, verified_session  # Dùng luồng xác thực và thu hồi JWT.
from chat_with_rag_handle.chat_handle import chat_handle, chat_history_with_roles, is_openrouter_region_error
from chat_with_rag_handle.secure import ApiSecurityMiddleware, response_security_headers, secure
from constants.constants import CONSTANTS  # Dùng giới hạn và cấu hình truy cập chung.
from database import attach_user_chat, engine, initialize_database  # Khởi tạo dữ liệu và quản lý kết nối.
from model.roles import format_roles, parse_roles
from model.schemas import (
    ChatInput, ChatMessage, ChatSessionName, ChatSessionRead, Credentials, Registration, RoleSelection, SessionToken,
)  # Dùng các lớp dữ liệu API.
from ORM.ORM_chat import Chat  # Nhập thực thể bảng chat.
from ORM.ORM_phien_chat import ChatSession  # Nhập bảng phiên của tài khoản.
from ORM.ORM_user import User  # Nhập thực thể bảng user.
from server_logging import error_log_fields, get_server_logger
from uploads import router as uploads_router  # Đăng ký các API lưu, liệt kê và mở PDF.

logger = get_server_logger(__name__)  # Giữ lỗi xử lý chat trong nhật ký server.


# Tạo bảng SQLite và mở khóa JWT trước khi xử lý yêu cầu.
@asynccontextmanager  # Đăng ký luồng khởi tạo và dọn kết nối.
async def lifespan(application: FastAPI) -> AsyncIterator[None]:  # Quản lý vòng đời ứng dụng.
    try:
        application.state.jwt_key = initialize_database()  # Tạo dữ liệu code first và đọc khóa bí mật.
    except Exception as error:
        logger.error("Không thể khởi động máy chủ chat (%s).", type(error).__name__, extra=error_log_fields(error))
        raise
    logger.info("Máy chủ chat đã khởi động.")
    try:  # Giữ khối dọn tài nguyên khi dừng máy chủ.
        yield  # Bắt đầu nhận yêu cầu HTTP.
    finally:  # Dọn tài nguyên kể cả khi máy chủ dừng do lỗi.
        engine.dispose()  # Đóng các kết nối SQLite đang rảnh.
        logger.info("Máy chủ chat đã dừng.")


app = FastAPI(title="Chat SQLite", lifespan=lifespan, openapi_url=None)  # Phục vụ API cho ứng dụng cục bộ.


app.add_middleware(ApiSecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CONSTANTS.ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=CONSTANTS.LOCAL_HOSTS)
app.add_middleware(SecureASGIMiddleware, secure=response_security_headers())


# Trả lỗi nhập liệu bằng tiếng Việt và không lặp lại mật khẩu trong phản hồi.
@app.exception_handler(RequestValidationError)  # Thay thông báo mặc định của FastAPI.
async def validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:  # Tìm thông báo theo trường nhập lỗi.
    location = error.errors()[0]["loc"]  # Lấy trường lỗi, kể cả lỗi trong một checkbox.
    field = "role" if "roles" in location else location[-1]
    chat_limit = f"{CONSTANTS.CHAT_TEXT_LIMIT:,}".replace(",", ".")  # Dùng dấu chấm phân cách hàng nghìn.
    messages = {  # Định nghĩa các thông báo phù hợp với giới hạn đầu vào.
        "phone": f"Số điện thoại phải có từ {CONSTANTS.PHONE_MIN_LENGTH} đến {CONSTANTS.PHONE_MAX_LENGTH} chữ số, có thể bắt đầu bằng dấu +.",  # Thông báo cho trường số điện thoại.
        "password": f"Mật khẩu phải dài từ {CONSTANTS.PASSWORD_MIN_LENGTH} đến {CONSTANTS.PASSWORD_MAX_LENGTH} ký tự.",  # Thông báo cho trường mật khẩu.
        "role": "Vai trò không hợp lệ.",  # Thông báo cho trường vai trò.
        "name": f"Tên phiên phải có từ 1 đến {CONSTANTS.CHAT_SESSION_NAME_LIMIT} ký tự.",
        "phien_chat": "Hãy chọn một phiên chat hợp lệ.",
        "text_chat": f"Tin nhắn phải có từ 1 đến {chat_limit} ký tự.",  # Thông báo cho nội dung chat.
    }  # Kết thúc danh sách thông báo.
    return JSONResponse({"detail": messages.get(field, "Dữ liệu gửi lên không hợp lệ.")}, status_code=422)  # Trả lỗi an toàn cho client.


# Tạo tài khoản bằng số điện thoại và cấp phiên ngay khi lưu thành công.
@app.post("/api/auth/register", response_model=SessionToken, status_code=201)  # Khai báo API đăng ký.
def register(data: Registration, request: Request, response: Response, db: DbSession) -> SessionToken:  # Nhận thông tin và vai trò của tài khoản mới.
    user = User(  # Tạo tài khoản với mã vai trò đã được xác thực.
        phone=data.phone.removeprefix("+"),  # Chuẩn hóa đầu số.
        password_hash=password_hasher.hash(data.password),  # Chỉ lưu mật khẩu đã băm.
        role=format_roles([data.role]),  # Lưu vai trò ban đầu theo định dạng text.
    )  # Kết thúc khởi tạo tài khoản.
    db.add(user)  # Đưa người dùng mới vào phiên ghi.
    try:  # Xử lý đăng ký trùng kể cả khi hai yêu cầu đến cùng lúc.
        db.flush()  # Nhận ID tự tăng trước khi tạo tên tệp chat.
        attach_user_chat(db, user, create=True)  # Tạo bảng chat riêng theo ORM.
        db.commit()  # Chỉ lưu đăng ký sau khi đã tạo tệp chat.
    except IntegrityError as error:  # Kiểm tra lỗi do SQLite trả về.
        db.rollback()  # Hủy giao dịch thất bại.
        if getattr(error.orig, "sqlite_errorcode", None) != SQLITE_CONSTRAINT_UNIQUE:  # Giữ nguyên lỗi SQLite không phải do trùng số.
            raise  # Báo lỗi thật để có thể tìm nguyên nhân.
        raise HTTPException(409, "Số điện thoại này đã được đăng ký.") from error  # Thông báo tài khoản đã tồn tại.
    return start_session(request, response, user)  # Cấp access token và refresh cookie.


# Đối chiếu mật khẩu và tạo phiên đăng nhập.
@app.post("/api/auth/login", response_model=SessionToken)  # Khai báo API đăng nhập.
def login(data: Credentials, request: Request, response: Response, db: DbSession) -> SessionToken:  # Nhận số điện thoại và mật khẩu.
    user = db.scalar(select(User).where(User.phone == data.phone.removeprefix("+")))  # Tìm tài khoản qua truy vấn có tham số.
    valid = password_hasher.verify(data.password, user.password_hash if user else dummy_hash)  # Kiểm tra mật khẩu kể cả khi số chưa đăng ký.
    if user is None or not valid:  # Dùng cùng một thông báo cho cả hai trường hợp sai.
        raise HTTPException(401, "Số điện thoại hoặc mật khẩu không đúng.")  # Từ chối đăng nhập.
    return start_session(request, response, user)  # Cấp cặp token mới cho phiên.


# Dùng refresh cookie để lấy access token mới trong thời hạn một ngày.
@app.post("/api/auth/refresh", response_model=SessionToken)  # Khai báo API gia hạn access token.
def refresh(request: Request, db: DbSession, refresh_token: Annotated[str | None, Cookie(alias=CONSTANTS.REFRESH_COOKIE)] = None) -> SessionToken:  # Đọc JWT từ cookie.
    user, session_id, expires = verified_session(request, db, refresh_token, "refresh")  # Kiểm tra hạn và trạng thái thu hồi của phiên.
    return access_session(request, user, session_id, expires)  # Cấp access mới cùng mã phiên mà không kéo dài refresh cookie.


@app.patch("/api/auth/role", response_model=RoleSelection)
def update_account_roles(data: RoleSelection, user: AuthenticatedUser, db: DbSession) -> RoleSelection:
    """Lưu vai trò của chính tài khoản lấy từ access token."""
    user.role = format_roles(data.roles)
    db.commit()
    return RoleSelection(roles=parse_roles(user.role))


# Thu hồi phiên trên máy chủ và xóa refresh cookie khỏi trình duyệt.
@app.post("/api/auth/logout", status_code=204)  # Khai báo API đăng xuất.
def logout(request: Request, db: DbSession) -> Response:  # Kết thúc phiên bằng cookie hoặc Bearer token hiện có.
    revoke_session(request, db)  # Từ chối sử dụng lại mọi JWT của phiên sau khi đăng xuất.
    response = Response(status_code=204)  # Tạo phản hồi không có nội dung.
    response.delete_cookie(CONSTANTS.REFRESH_COOKIE, path=CONSTANTS.COOKIE_PATH, httponly=True, samesite="strict", secure=request.url.scheme == "https")  # Xóa đúng cookie và đường dẫn đã cấp.
    return response  # Gửi chỉ thị xóa cookie cho trình duyệt.


def _require_chat_session(session_id: int, db: DbSession) -> ChatSession:
    """Tìm phiên trong tệp SQLite đã gắn của tài khoản."""
    record = db.get(ChatSession, session_id)
    if record is None:
        raise HTTPException(404, "Không tìm thấy phiên chat.")
    return record


def _chat_turn_counts(user_id: int):
    """Đếm mỗi câu hỏi đã lưu là một lượt, kể cả ngoài phần lịch sử đang hiển thị."""
    return select(Chat.phien_chat, func.count().label("turn_count")).where(
        Chat.user_id == user_id, Chat.role == CONSTANTS.CHAT_ROLE.user.value,
    ).group_by(Chat.phien_chat)


def _session_turn_count(user_id: int, session_id: int, db: DbSession) -> int:
    """Tra tổng số lượt của một phiên từ SQLite."""
    counts = _chat_turn_counts(user_id).where(Chat.phien_chat == session_id).subquery()
    return db.scalar(select(counts.c.turn_count)) or 0


def _chat_messages(rows: list[Chat], user_id: int, session_id: int, db: DbSession) -> list[ChatMessage]:
    """Kiểm tra quyền nguồn và kèm tổng số lượt để giao diện đồng bộ khi mở phiên."""
    messages = chat_history_with_roles(rows, user_id, db)
    if messages:
        messages[-1].session_turn_count = _session_turn_count(user_id, session_id, db)
    return messages


@app.get("/api/chat/sessions", response_model=list[ChatSessionRead])
def list_chat_sessions(user: AuthenticatedUser, db: DbSession) -> list[ChatSessionRead]:
    """Liệt kê các phiên kèm tổng số lượt hỏi đáp."""
    attach_user_chat(db, user)
    counts = dict(db.execute(_chat_turn_counts(user.id)).tuples().all())
    return [
        ChatSessionRead.model_validate(record).model_copy(update={"turn_count": counts.get(record.id, 0)})
        for record in db.scalars(select(ChatSession).order_by(ChatSession.id.desc()))
    ]


@app.post("/api/chat/sessions", response_model=ChatSessionRead, status_code=201)
def create_chat_session(user: AuthenticatedUser, db: DbSession) -> ChatSession:
    """Tạo phiên với mã bắt đầu từ số phiên đang có cộng một."""
    attach_user_chat(db, user)
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")  # Hai lượt tạo cùng lúc không lấy trùng mã.
    codes = set(db.scalars(select(ChatSession.code)))
    code = len(codes) + 1
    while code in codes:
        code += 1  # Bỏ qua mã còn dùng sau khi xóa một phiên ở giữa.
    record = ChatSession(code=code, name=CONSTANTS.DEFAULT_CHAT_SESSION_NAME)
    db.add(record)
    db.commit()
    return record


@app.patch("/api/chat/sessions/{session_id}", response_model=ChatSessionRead)
def rename_chat_session(session_id: int, data: ChatSessionName, user: AuthenticatedUser, db: DbSession) -> ChatSessionRead:
    """Lưu tên mới và trả cả số lượt của phiên."""
    attach_user_chat(db, user)
    record = _require_chat_session(session_id, db)
    record.name = data.name
    db.commit()
    return ChatSessionRead.model_validate(record).model_copy(update={
        "turn_count": _session_turn_count(user.id, session_id, db),
    })


@app.delete("/api/chat/sessions/{session_id}", status_code=204, response_class=Response)
def delete_chat_session(session_id: int, user: AuthenticatedUser, db: DbSession) -> Response:
    """Xóa phiên và các tin nhắn của nó trong cùng giao dịch."""
    attach_user_chat(db, user)
    db.delete(_require_chat_session(session_id, db))
    db.commit()
    return Response(status_code=204)


# Lấy tối đa 100 tin nhắn gần nhất trong phiên đang mở.
@app.get("/api/chat", response_model=list[ChatMessage])  # Khai báo API đọc lịch sử.
def chat_history(phien_chat: Annotated[int, Query(gt=0)], user: AuthenticatedUser, db: DbSession) -> list[ChatMessage]:
    attach_user_chat(db, user)
    _require_chat_session(phien_chat, db)
    statement = select(Chat).where(Chat.user_id == user.id, Chat.phien_chat == phien_chat)
    statement = statement.order_by(Chat.id.desc()).limit(CONSTANTS.CHAT_HISTORY_LIMIT)
    return _chat_messages(list(reversed(db.scalars(statement).all())), user.id, phien_chat, db)


# Xóa tin nhắn của phiên đang mở và giữ phiên để trò chuyện tiếp.
@app.delete("/api/chat", status_code=204, response_class=Response)
def clear_chat(phien_chat: Annotated[int, Query(gt=0)], user: AuthenticatedUser, db: DbSession) -> Response:
    attach_user_chat(db, user)
    _require_chat_session(phien_chat, db)
    db.execute(delete(Chat).where(Chat.user_id == user.id, Chat.phien_chat == phien_chat))
    db.commit()  # Hoàn tất ghi SQLite trước khi báo thành công.
    return Response(status_code=204)  # Phản hồi không có nội dung.


# Tra cứu PDF của tài khoản và lưu cặp tin nhắn vào SQLite.
@app.post("/api/chat", response_model=list[ChatMessage], status_code=201)
def send_chat(
    data: ChatInput, phien_chat: Annotated[int, Query(gt=0)], user: AuthenticatedUser, db: DbSession, request: Request,
) -> list[ChatMessage]:
    secure.limit_account(request, user.id, "chat")
    # Giữ thông tin cấu hình và nội dung PDF trong server khi xử lý lỗi.
    try:
        attach_user_chat(db, user)  # RAG đọc và ghi lịch sử trong tệp của tài khoản.
        _require_chat_session(phien_chat, db)
        messages = chat_handle(data.text_chat, user.id, phien_chat, db)
        return _chat_messages(messages, user.id, phien_chat, db)
    except HTTPException:
        raise
    except (SQLAlchemyError, SQLiteError) as error:
        # Phiên có thể đã bị xóa ở tab khác trong lúc chờ AI trả lời.
        if (
            isinstance(error, IntegrityError)
            and getattr(error.orig, "sqlite_errorcode", None) == SQLITE_CONSTRAINT_FOREIGNKEY
        ):
            raise HTTPException(404, "Không tìm thấy phiên chat.") from None
        logger.error("Lỗi truy cập cơ sở dữ liệu chat (%s).", type(error).__name__, extra=error_log_fields(error))
        raise HTTPException(500, "Chưa thể đọc hoặc lưu dữ liệu chat. Vui lòng thử lại.") from None
    except (APIError, ChromaError, OSError, ValueError) as error:
        if isinstance(error, APIError) and is_openrouter_region_error(error):
            logger.warning(
                "OpenRouter trả HTTP 403 vì model trả lời chưa khả dụng ở khu vực này.",
                extra=error_log_fields(error),
            )
            raise HTTPException(502, "OpenRouter chưa cung cấp model trả lời này ở khu vực của máy chủ.") from None
        logger.error("Không thể tạo câu trả lời RAG (%s).", type(error).__name__, extra=error_log_fields(error))
        raise HTTPException(502, "Chưa thể tạo câu trả lời từ tài liệu. Vui lòng thử lại.") from None
    except Exception as error:
        logger.error("Lỗi ngoài dự kiến khi xử lý chat (%s).", type(error).__name__, extra=error_log_fields(error))
        raise HTTPException(500, "Chưa thể xử lý lượt chat. Vui lòng thử lại.") from None


app.include_router(uploads_router)  # Ưu tiên các tuyến PDF trước khi phục vụ bản build React.

client_dist = CONSTANTS.CLIENT_DIST_DIR  # Xác định thư mục chứa bản build React.
if (client_dist / "index.html").is_file():  # Chỉ phục vụ tệp tĩnh sau khi đã build client.
    add_type("text/javascript", ".mjs")  # Đảm bảo trình duyệt nhận worker PDF là JavaScript module.

    # Phục vụ điểm vào React khi mở trực tiếp hoặc tải lại một trang con.
    @app.get("/signin", include_in_schema=False)  # Cho phép mở trực tiếp và tải lại trang đăng nhập.
    @app.get("/NapDuLieu", include_in_schema=False)  # Định tuyến vào trang Nạp Dữ liệu.
    @app.get("/vtdbhandle", include_in_schema=False)  # Mở trang chọn các trang cần xử lý vector.
    @app.get("/chat", include_in_schema=False)  # Định tuyến vào trang Chat.
    def client_page() -> FileResponse:  # Trả cùng HTML để React chọn đúng màn hình.
        return FileResponse(client_dist / "index.html", headers={"Cache-Control": "no-cache"})  # Kiểm tra bản HTML mới mỗi lần tải lại.

    # Đưa các yêu cầu mở trang chưa khớp vào bộ định tuyến React.
    @app.exception_handler(404)  # Giữ bản build hoạt động khi người dùng vào trực tiếp một URL ứng dụng.
    async def client_not_found(request: Request, error: StarletteHTTPException) -> Response:  # Tách yêu cầu mở trang khỏi tài nguyên bị thiếu.
        path = request.url.path.strip("/")  # Bỏ dấu gạch chéo ở đầu và cuối khi phân loại.
        section = path.split("/", 1)[0].lower()  # Nhận diện vùng dành cho API và tệp tĩnh.
        wants_page = request.method == "GET" and "text/html" in request.headers.get("accept", "")  # Chỉ nhận yêu cầu mở trang bằng trình duyệt.
        if wants_page and section not in {"api", "assets"} and "." not in path.rsplit("/", 1)[-1]:  # Giữ lỗi gốc cho API và tài nguyên không tồn tại.
            return client_page()  # Để React kiểm tra phiên rồi xử lý URL.
        return await http_exception_handler(request, error)  # Trả lỗi 404 chuẩn của FastAPI.

    app.mount("/", StaticFiles(directory=client_dist, html=True), name="client")  # Gắn bản build sau các tuyến API và trang con.
