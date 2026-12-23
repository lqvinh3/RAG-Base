from secrets import token_hex  # Tạo mã ngẫu nhiên cho phiên và token.
from time import time  # Tính hạn token bằng số giây UTC.
from typing import Annotated  # Khai báo kiểu dữ liệu cho phần xác thực.

import jwt  # Ký và kiểm tra JWT bằng PyJWT.
from fastapi import Depends, HTTPException, Request, Response  # Nhập các kiểu dùng cho xác thực.
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer  # Đọc Bearer token trong header.
from fastapi.security.utils import get_authorization_scheme_param  # Tách Bearer token khi đăng xuất.
from pwdlib import PasswordHash  # Băm và đối chiếu mật khẩu bằng Argon2.
from sqlalchemy import delete, select  # Kiểm tra và dọn thông tin thu hồi.
from sqlalchemy.dialects.sqlite import insert  # Ghi phiên đã thu hồi an toàn khi có hai lượt đăng xuất.
from sqlalchemy.orm import Session  # Khai báo kiểu dữ liệu của phiên DB.

from constants.constants import CONSTANTS  # Dùng cùng cấu hình JWT và cookie với API.
from database import get_db  # Cấp phiên truy vấn người dùng.
from model.roles import parse_roles
from model.schemas import SessionToken  # Định dạng dữ liệu xác thực gửi về React.
from ORM.ORM_revokedSession import RevokedSession  # Tra danh sách các phiên đã đăng xuất.
from ORM.ORM_user import User  # Dùng thực thể SQLAlchemy của tài khoản.

password_hasher = PasswordHash.recommended()  # Chọn cách băm Argon2 của pwdlib.
dummy_hash = password_hasher.hash(token_hex(32))  # Cân bằng thời gian kiểm tra nếu chưa có tài khoản.
bearer = HTTPBearer(auto_error=False)  # Giữ thông báo xác thực bằng tiếng Việt.
DbSession = Annotated[Session, Depends(get_db)]  # Dùng chung kiểu tham số phiên SQLAlchemy.


# Ký JWT có mã phiên chung cho access token và refresh token.
def create_token(request: Request, user_id: int, kind: str, expires: int, session_id: str, session_expires: int) -> str:  # Phát hành một JWT theo loại và hạn.
    claims = {  # Chuẩn bị các trường được ký.
        "sub": str(user_id),  # Lưu mã người dùng dưới dạng chuỗi theo chuẩn JWT.
        "kind": kind + "_session",  # Phân biệt định dạng phiên mới và hai loại JWT.
        "iat": int(time()),  # Lưu thời điểm cấp token.
        "exp": expires,  # Lưu thời điểm JWT hết hiệu lực.
        "sid": session_id,  # Liên kết mọi JWT phát hành trong cùng một phiên.
        "session_exp": session_expires,  # Giữ hạn của refresh token gốc.
        "jti": token_hex(16),  # Giúp mỗi JWT có mã định danh riêng.
    }  # Kết thúc dữ liệu JWT.
    return jwt.encode(claims, request.app.state.jwt_key, algorithm=CONSTANTS.JWT_ALGORITHM)  # Ký JWT bằng khóa của SQLite.


# Đọc mã tài khoản, mã phiên và hạn gốc từ JWT đã xác thực.
def session_claims(request: Request, raw_token: str | None, kind: str) -> tuple[int, str, int]:  # Chỉ đọc token đúng loại và còn hạn.
    if not raw_token:  # Từ chối yêu cầu không có token.
        raise HTTPException(401, "Bạn cần đăng nhập.", headers=CONSTANTS.AUTH_HEADER)  # Yêu cầu client dùng phiên hiện tại.
    try:  # Chuyển lỗi chữ ký và dữ liệu JWT thành lỗi xác thực.
        claims = jwt.decode(raw_token, request.app.state.jwt_key, algorithms=[CONSTANTS.JWT_ALGORITHM], options={"require": ["sub", "iat", "exp", "kind", "jti"]})  # Chỉ chấp nhận JWT ký đúng.
        if kind == "refresh" and claims["kind"] == "refresh":  # Cho cookie phiên trước khi nâng cấp tiếp tục làm mới access token.
            return int(claims["sub"]), claims["jti"], claims["exp"]  # Dùng mã riêng của refresh cũ làm mã phiên ổn định.
        if claims["kind"] != kind + "_session":  # Bắt buộc access mới đi kèm mã phiên có thể thu hồi.
            raise jwt.InvalidTokenError("Sai loại token.")  # Từ chối token được cấp cho thao tác khác.
        session_id, expires = claims.get("sid"), claims.get("session_exp")  # Đọc thông tin thu hồi có chữ ký.
        if not isinstance(session_id, str) or len(session_id) != 32 or type(expires) is not int or expires <= int(time()):
            raise jwt.InvalidTokenError("Mã phiên không hợp lệ.")  # Từ chối JWT thiếu dữ liệu phiên.
        return int(claims["sub"]), session_id, expires  # Trả thông tin đã xác thực.
    except (jwt.InvalidTokenError, TypeError, ValueError) as error:  # Xử lý JWT sai hoặc hết hạn.
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.", headers=CONSTANTS.AUTH_HEADER) from error  # Yêu cầu xác thực lại.


# Kiểm tra danh sách thu hồi và trả tài khoản của JWT đang dùng.
def verified_session(request: Request, db: Session, raw_token: str | None, kind: str) -> tuple[User, str, int]:  # Dùng chung cho các API cần xác thực.
    user_id, session_id, expires = session_claims(request, raw_token, kind)  # Xác thực chữ ký trước khi truy vấn.
    revoked = db.scalar(select(RevokedSession.id).where(RevokedSession.sessionID == session_id))  # Kiểm tra phiên đã đăng xuất.
    if revoked is not None:  # Từ chối mọi JWT còn hạn thuộc phiên đã hủy.
        raise HTTPException(401, "Phiên đăng nhập đã được đăng xuất.", headers=CONSTANTS.AUTH_HEADER)  # Yêu cầu đăng nhập mới.
    user = db.get(User, user_id)  # Lấy tài khoản của phiên.
    if user is None:  # Kiểm tra tài khoản vẫn còn tồn tại.
        raise HTTPException(401, "Tài khoản không còn tồn tại.", headers=CONSTANTS.AUTH_HEADER)  # Từ chối token của tài khoản bị xóa.
    return user, session_id, expires  # Trả thông tin phiên đã xác thực.


# Đọc access token và cấp tài khoản hiện tại cho API chat và PDF.
def current_user(request: Request, db: DbSession, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> User:  # Xác thực Bearer token.
    raw_token = credentials.credentials if credentials else None  # Lấy token nếu có Bearer header.
    user, _, _ = verified_session(request, db, raw_token, "access")  # Xác thực phiên và lấy tài khoản.
    return user  # Trả chủ sở hữu dữ liệu.


AuthenticatedUser = Annotated[User, Depends(current_user)]  # Chia sẻ kiểu xác thực cho chat và tệp PDF.


# Cấp access token mới cho một phiên đã được xác thực.
def access_session(request: Request, user: User, session_id: str, session_expires: int) -> SessionToken:  # Giữ mã phiên khi làm mới.
    now = int(time())
    # Access token kết thúc cùng phiên nếu phiên còn dưới một giờ.
    expires = min(now + CONSTANTS.ACCESS_SECONDS, session_expires)
    if expires <= now:
        raise HTTPException(401, "Phiên đăng nhập đã hết hạn.", headers=CONSTANTS.AUTH_HEADER)
    token = create_token(request, user.id, "access", expires, session_id, session_expires)
    roles = parse_roles(user.role)  # Đọc các vai trò hiện tại từ SQLite.
    return SessionToken(
        access_token=token, expires_in=expires - now, phone=user.phone,
        role=roles[0] if roles else None, roles=roles, available_roles=list(CONSTANTS.ROLE),
    )


# Cấp refresh cookie và access token sau khi đăng nhập hoặc đăng ký.
def start_session(request: Request, response: Response, user: User) -> SessionToken:  # Tạo mã phiên riêng cho lượt đăng nhập.
    session_id = token_hex(16)  # Tạo mã ngẫu nhiên để có thể thu hồi riêng phiên này.
    expires = int(time()) + CONSTANTS.REFRESH_SECONDS  # Tính hạn gốc của refresh token.
    refresh = create_token(request, user.id, "refresh", expires, session_id, expires)  # Ký refresh token của phiên.
    response.set_cookie(  # Đưa refresh token vào cookie do trình duyệt quản lý.
        key=CONSTANTS.REFRESH_COOKIE, value=refresh, max_age=CONSTANTS.REFRESH_SECONDS, path=CONSTANTS.COOKIE_PATH,  # Giới hạn hạn và đường dẫn gửi cookie.
        httponly=True, samesite="strict", secure=request.url.scheme == "https",  # Hạn chế truy cập từ JavaScript và website khác.
    )  # Hoàn tất ghi cookie.
    return access_session(request, user, session_id, expires)  # Cấp access token cùng mã phiên.


# Từ chối sử dụng lại refresh cookie và access token của phiên đăng xuất.
def revoke_session(request: Request, db: Session) -> None:  # Ghi mã phiên cần thu hồi vào SQLite.
    scheme, access = get_authorization_scheme_param(request.headers.get("authorization"))  # Lấy Bearer nếu trình duyệt còn access token.
    candidates = (("refresh", request.cookies.get(CONSTANTS.REFRESH_COOKIE)), ("access", access if scheme.lower() == "bearer" else None))  # Nhận cả hai token có thể đại diện phiên.
    sessions: dict[str, int] = {}  # Gom mã phiên trùng nhau trước khi ghi.
    for kind, token in candidates:  # Đọc những token thực sự có trong yêu cầu.
        if not token:  # Bỏ qua nếu một token đã bị mất.
            continue  # Dùng token còn lại để thu hồi khi có thể.
        try:  # Token hết hạn hoặc không hợp lệ không làm hỏng đăng xuất.
            _, session_id, expires = session_claims(request, token, kind)  # Chỉ thu hồi mã phiên có chữ ký hợp lệ.
        except HTTPException:  # Token không còn dùng được.
            continue  # Vẫn cho phép xóa cookie khỏi trình duyệt.
        sessions[session_id] = expires + CONSTANTS.ACCESS_SECONDS  # Giữ bản ghi tới khi mọi access token có thể cấp đã hết hạn.
    if sessions:  # Không cần ghi SQLite nếu không có phiên hợp lệ.
        db.execute(delete(RevokedSession).where(RevokedSession.expiresAt <= int(time())))  # Dọn các mã thu hồi đã hết hiệu lực.
        db.execute(insert(RevokedSession).values([{"sessionID": sid, "expiresAt": expires} for sid, expires in sessions.items()]).on_conflict_do_nothing(index_elements=["sessionID"]))  # Cùng một phiên có thể được đăng xuất nhiều lần.
        db.commit()  # Hoàn tất thu hồi trước khi API báo đăng xuất thành công.
