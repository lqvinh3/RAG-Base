from collections.abc import AsyncIterator  # Khai báo kiểu cho vòng đời FastAPI.
from contextlib import asynccontextmanager  # Chuẩn bị cơ sở dữ liệu khi ứng dụng khởi động.
from logging import getLogger  # Ghi lỗi dịch vụ RAG trên server.
from mimetypes import add_type  # Khai báo kiểu JavaScript module cho worker PDF.
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE  # Phân biệt lỗi trùng số điện thoại với lỗi SQLite khác.
from typing import Annotated  # Khai báo tham số xác thực và cookie.

from chromadb.errors import ChromaError  # Nhận lỗi tra cứu kho PDF.
from fastapi import Cookie, FastAPI, HTTPException, Request, Response  # Nhập các cấu phần của API.
from fastapi.exception_handlers import http_exception_handler  # Giữ phản hồi chuẩn cho các lỗi HTTP.
from fastapi.exceptions import RequestValidationError  # Xử lý lỗi nhập liệu mà không trả dữ liệu nhạy cảm.
from fastapi.middleware.cors import CORSMiddleware  # Chỉ cấp CORS cho các nguồn React cục bộ.
from fastapi.responses import FileResponse, JSONResponse  # Trả lỗi API và điểm vào của React.
from fastapi.staticfiles import StaticFiles  # Phục vụ bản React đã đóng gói.
from limits import RateLimitItemPerMinute  # Khai báo số yêu cầu tối đa mỗi phút.
from limits.storage import MemoryStorage  # Lưu bộ đếm trong tiến trình FastAPI.
from limits.strategies import FixedWindowRateLimiter  # Áp dụng giới hạn theo cửa sổ thời gian.
from openai import APIError  # Nhận lỗi OpenRouter qua LangChain.
from secure import Secure  # Chuẩn bị các header bảo mật HTTP cho FastAPI.
from secure.headers import ContentSecurityPolicy, ReferrerPolicy, XContentTypeOptions, XFrameOptions  # Chọn chính sách cho website cục bộ.
from secure.middleware import SecureASGIMiddleware  # Áp dụng các header cho phản hồi API và trang web.
from sqlalchemy import select  # Dùng truy vấn SQLAlchemy có tham số.
from sqlalchemy.exc import IntegrityError  # Bắt lỗi ràng buộc khi lưu tài khoản.
from starlette.exceptions import HTTPException as StarletteHTTPException  # Nhận lỗi không tìm thấy từ máy chủ tệp tĩnh.
from starlette.middleware.trustedhost import TrustedHostMiddleware  # Kiểm tra Host của yêu cầu.

from auth import AuthenticatedUser, DbSession  # Dùng kiểu xác thực và phiên SQLite.
from auth import access_session, dummy_hash, password_hasher, revoke_session, start_session, verified_session  # Dùng luồng xác thực và thu hồi JWT.
from chat_with_rag_handle.chat_handle import chat_handle, chat_history_with_roles  # Chạy luồng tìm tài liệu và lưu chat.
from constants.constants import CONSTANTS  # Dùng giới hạn và cấu hình truy cập chung.
from database import engine, initialize_database  # Khởi tạo dữ liệu và quản lý kết nối.
from model.roles import format_roles, parse_roles
from model.schemas import ChatInput, ChatMessage, Credentials, Registration, RoleSelection, SessionToken  # Dùng các lớp dữ liệu API.
from ORM.ORM_chat import Chat  # Nhập thực thể bảng chat.
from ORM.ORM_user import User  # Nhập thực thể bảng user.
from uploads import router as uploads_router  # Đăng ký các API lưu, liệt kê và mở PDF.

logger = getLogger(__name__)  # Giữ lỗi xử lý chat trong nhật ký server.
AUTH_LIMIT = RateLimitItemPerMinute(CONSTANTS.AUTH_PER_MINUTE)  # Tối đa mười lần đăng ký hoặc đăng nhập mỗi phút trên một IP.
API_LIMIT = RateLimitItemPerMinute(CONSTANTS.API_PER_MINUTE)  # Tối đa sáu mươi yêu cầu API mỗi phút trên một IP.
limiter = FixedWindowRateLimiter(MemoryStorage())  # Khởi tạo bộ giới hạn cho ứng dụng cục bộ.


# Tạo bảng SQLite và mở khóa JWT trước khi xử lý yêu cầu.
@asynccontextmanager  # Đăng ký luồng khởi tạo và dọn kết nối.
async def lifespan(application: FastAPI) -> AsyncIterator[None]:  # Quản lý vòng đời ứng dụng.
    application.state.jwt_key = initialize_database()  # Tạo dữ liệu code first và đọc khóa bí mật.
    try:  # Giữ khối dọn tài nguyên khi dừng máy chủ.
        yield  # Bắt đầu nhận yêu cầu HTTP.
    finally:  # Dọn tài nguyên kể cả khi máy chủ dừng do lỗi.
        engine.dispose()  # Đóng các kết nối SQLite đang rảnh.


app = FastAPI(title="Chat SQLite", lifespan=lifespan, docs_url=None, redoc_url=None)  # Khởi tạo API với mô tả OpenAPI dạng JSON.


# Kiểm tra nguồn gửi, giới hạn lượt gọi và chặn cache phản hồi API.
@app.middleware("http")  # Áp dụng kiểm tra trước khi chạy các endpoint.
async def protect_api(request: Request, call_next) -> Response:  # Bảo vệ đường dẫn API theo cấu hình cục bộ.
    if not request.url.path.startswith("/api/"):  # Bỏ qua bộ đếm khi tải tệp giao diện.
        return await call_next(request)  # Chuyển yêu cầu giao diện cho Vite hoặc StaticFiles.
    origin = request.headers.get("origin")  # Đọc nguồn của trình duyệt để kiểm tra CSRF.
    client_ip = request.client.host if request.client else "unknown"  # Lấy địa chỉ IP từ kết nối.
    is_auth = request.url.path.rstrip("/") in CONSTANTS.AUTH_PATHS  # Nhận diện đăng ký và đăng nhập.
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin is not None and origin not in CONSTANTS.ORIGINS:  # Chặn nguồn lạ khi có thao tác thay đổi.
        response = JSONResponse({"detail": "Nguồn yêu cầu không được phép."}, status_code=403)  # Từ chối trước khi đọc dữ liệu.
    elif not limiter.hit(API_LIMIT, "api", client_ip) or (is_auth and not limiter.hit(AUTH_LIMIT, "auth", client_ip)):  # Áp dụng cả giới hạn chung lẫn giới hạn đăng nhập.
        response = JSONResponse({"detail": "Bạn thao tác quá nhanh. Hãy thử lại sau một phút."}, status_code=429, headers={"Retry-After": "60"})  # Thông báo thời gian thử lại.
    else:  # Xử lý yêu cầu từ nguồn hợp lệ còn lượt gọi.
        response = await call_next(request)  # Chuyển yêu cầu đến endpoint tương ứng.
    response.headers["Cache-Control"] = "no-store"  # Ngăn cache lưu token hoặc nội dung riêng tư.
    return response  # Trả kết quả sau khi kiểm tra.


app.add_middleware(  # Thêm CORS cho React và các lệnh kiểm tra cục bộ.
    CORSMiddleware, allow_origins=CONSTANTS.ORIGINS, allow_credentials=True,  # Cho gửi refresh cookie từ nguồn đã cho phép.
    allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],  # Cho phép React chỉnh role và xóa PDF.
)  # Hoàn tất cấu hình CORS.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=CONSTANTS.LOCAL_HOSTS)  # Từ chối Host ngoài hai địa chỉ cục bộ.
app.add_middleware(  # Thêm các header bảo mật tương đương những phần cần dùng của Helmet.
    SecureASGIMiddleware,  # Áp dụng header cho cả API và giao diện đã build.
    secure=Secure(  # Tạo chính sách vừa đủ cho tài nguyên phục vụ cùng địa chỉ.
        csp=ContentSecurityPolicy().default_src("'self'").img_src("'self'", "blob:").base_uri("'none'").frame_ancestors("'none'").object_src("'none'").form_action("'self'"),  # Hiển thị PNG do trình duyệt tạo từ PDF.
        referrer=ReferrerPolicy().no_referrer(),  # Không chuyển địa chỉ trang trong referrer.
        xcto=XContentTypeOptions(),  # Không cho trình duyệt tự đoán kiểu tệp.
        xfo=XFrameOptions().deny(),  # Chặn nhúng trang trong iframe.
    ),  # Kết thúc chính sách header.
)  # Kết thúc lớp bảo mật.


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
        db.commit()  # Lưu tài khoản và nhận ID tự tăng.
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


# Lấy tối đa 100 tin nhắn gần nhất của tài khoản đang đăng nhập.
@app.get("/api/chat", response_model=list[ChatMessage])  # Khai báo API đọc lịch sử.
def chat_history(user: AuthenticatedUser, db: DbSession) -> list[ChatMessage]:  # Chỉ truy vấn tin nhắn của người dùng trong token.
    statement = select(Chat).where(Chat.user_id == user.id).order_by(Chat.id.desc()).limit(CONSTANTS.CHAT_HISTORY_LIMIT)  # Chọn 100 tin nhắn mới nhất theo ID.
    return chat_history_with_roles(list(reversed(db.scalars(statement).all())), user.id, db)  # Kiểm tra lại quyền PDF trước khi trả lịch sử.


# Tra cứu PDF của tài khoản và lưu cặp tin nhắn vào SQLite.
@app.post("/api/chat", response_model=list[ChatMessage], status_code=201)
def send_chat(data: ChatInput, user: AuthenticatedUser, db: DbSession) -> list[Chat]:
    # Giữ thông tin cấu hình và nội dung PDF trong server khi xử lý lỗi.
    try:
        return chat_handle(data.text_chat, user.id, db)
    except (APIError, ChromaError, OSError, ValueError) as error:
        logger.error("Không thể tạo câu trả lời RAG (%s).", type(error).__name__)
        raise HTTPException(502, "Chưa thể tạo câu trả lời từ tài liệu. Vui lòng thử lại.") from None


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
