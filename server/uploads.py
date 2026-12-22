import re  # Chuẩn hóa tên dùng để ghi tệp trên máy chủ.
from datetime import datetime, timedelta, timezone  # Sinh tên tệp theo mốc UTC và xử lý trùng mili giây.
from logging import getLogger  # Ghi lỗi dọn tệp tạm trên máy chủ.
from pathlib import Path  # Thao tác với thư mục PDF và tệp tạm.
from tempfile import NamedTemporaryFile  # Tạo tệp tạm riêng cho từng lượt tải.

from fastapi import APIRouter, HTTPException, Query, Request, Response  # Khai báo các API và phản hồi PDF.
from fastapi.concurrency import run_in_threadpool  # Tách xử lý PDF và SQLite khỏi vòng lặp HTTP.
from fastapi.responses import FileResponse  # Trả PDF theo luồng thay vì giữ cả tệp trong bộ nhớ.
from pypdf import PdfReader  # Đọc PDF và xác minh số trang trên máy chủ.
from pypdf.errors import PdfReadError  # Nhận biết PDF hỏng hoặc không đọc được.
from sqlalchemy import delete, select  # Đọc và xóa bản ghi theo tài khoản.
from sqlalchemy.exc import SQLAlchemyError  # Xử lý lỗi giao dịch SQLite.
from sqlalchemy.orm import Session  # Khai báo kiểu phiên SQLite.

from auth import AuthenticatedUser, DbSession  # Lấy chủ sở hữu từ JWT hợp lệ.
from create_vector_db_handle.create_vector_db_handle import (
    completed_vector_step, forget_vector_job, is_vector_job_active, list_vector_jobs, queue_vector_job, vector_jobs_lock,
)
from constants.constants import CONSTANTS  # Dùng tham số và đường dẫn PDF chung.
from model.roles import format_roles
from model.schemas import CreateVectorDb, FileUploadRead, RoleSelection, VectorDbJob  # Chỉ trả dữ liệu mà giao diện cần.
from model.timestamps import format_stamp  # Dùng cùng định dạng thời gian với SQLite.
from ORM.ORM_fileUpload import FileUpload  # Ánh xạ bảng fileUpload.

router = APIRouter(prefix="/api/files", tags=["PDF"])  # Gom các API của danh sách PDF.
logger = getLogger(__name__)  # Dùng nhật ký của mô-đun quản lý PDF.


# Đọc số trang từ tệp tạm trước khi ghi bản ghi vào SQLite.
def read_page_count(path: Path) -> int:  # Xác minh tệp thực sự là PDF có thể đọc.
    try:  # Chuyển lỗi nội dung thành phản hồi 422.
        with path.open("rb") as source:  # Để pypdf truy cập luồng trên đĩa.
            if source.read(5) != b"%PDF-":  # Kiểm tra chữ ký PDF trước khi phân tích.
                raise PdfReadError("Không tìm thấy chữ ký PDF.")  # Báo sai định dạng đầu tệp.
            source.seek(0)  # Đưa con trỏ về đầu cho pypdf.
            reader = PdfReader(source)  # Phân tích tài liệu từ luồng PDF.
            if reader.is_encrypted:  # Không thể đếm chính xác nếu tài liệu cần mật khẩu.
                raise HTTPException(422, "PDF yêu cầu mật khẩu. Hãy chọn bản đã mở khóa.")  # Hướng dẫn người dùng chọn tệp phù hợp.
            pages = len(reader.pages)  # Đếm số trang từ nội dung tệp.
            if pages < 1:  # Chỉ lưu tài liệu có ít nhất một trang.
                raise PdfReadError("PDF không có trang.")  # Xử lý như PDF không hợp lệ.
            return pages  # Trả số trang do máy chủ kiểm tra.
    except (PdfReadError, ValueError, TypeError, KeyError, RecursionError) as error:  # Nhận biết nội dung PDF không đọc được.
        raise HTTPException(422, "Không đọc được số trang của tệp PDF này.") from error  # Trả lỗi mà không lưu thông tin.


# Chuyển tệp tạm sang tên chính thức và ghi bản ghi cùng chủ sở hữu.
def store_file(staged: Path, original: str, byte_count: int, user_id: int, db: Session) -> FileUpload:  # Hoàn tất hai bước lưu.
    pages = read_page_count(staged)  # Tính số trang trước khi cấp tên chính thức.
    safe_stem = re.sub(r"[^\w -]", "_", original).strip(" _-")[:80].rstrip() or "tai_lieu"  # Loại ký tự đường dẫn và giới hạn tên trên đĩa.
    moment = datetime.now(timezone.utc)  # Dùng chung một thời điểm cho tên tệp và SQLite.
    while True:  # Tìm tên chưa bị lượt tải khác dùng cùng mili giây.
        stamped = format_stamp(moment)  # Tạo hậu tố thời gian theo đúng định dạng.
        stored_name = f"{safe_stem}__U_{user_id}_{stamped}{CONSTANTS.PDF_EXTENSION}"  # Ghép tên an toàn, mã người dùng và thời điểm.
        destination = CONSTANTS.UPLOAD_DIR / stored_name  # Chỉ ghi vào thư mục PDF của máy chủ.
        try:  # Giành quyền dùng tên bằng cách tạo tệp độc quyền.
            with destination.open("xb"):  # Không ghi đè một tệp đã tồn tại.
                pass  # Chỉ giữ chỗ tên trước khi đổi tên tệp tạm.
            break  # Dùng tên đã giữ chỗ thành công.
        except FileExistsError:  # Tên bị trùng khi tải nhiều tệp cùng lúc.
            moment += timedelta(milliseconds=1)  # Tiến thêm một mili giây rồi thử lại.

    try:  # Dọn tệp chính thức nếu thao tác ghi SQLite không hoàn tất.
        staged.replace(destination)  # Đổi tên nguyên tử trong cùng thư mục lưu.
        record = FileUpload(  # Tạo bản ghi gắn với người dùng trong access token.
            userID=user_id, pathFile=f"{CONSTANTS.UPLOAD_FOLDER_NAME}/{stored_name}", pages=pages,  # Lưu chủ sở hữu, vị trí và số trang.
            fileName=original, fileNameStore=stored_name, extention=CONSTANTS.PDF_EXTENSION, dung_luong=byte_count,  # Lưu hai tên và dung lượng.
            creteAt=stamped, updateAt=stamped,  # Dùng cùng mốc thời gian như tên trên đĩa.
        )  # Kết thúc bản ghi PDF.
        db.add(record)  # Đưa bản ghi vào giao dịch.
        db.commit()  # Chỉ xác nhận tải xong sau khi SQLite ghi thành công.
    except Exception:  # Dọn cả tệp giữ chỗ khi ghi hoặc đổi tên thất bại.
        try:  # Luôn thử dọn tệp dù SQLite không hoàn tất rollback.
            db.rollback()  # Hủy giao dịch đang ghi.
        finally:  # Thực hiện bước dọn tệp trên đĩa.
            destination.unlink(missing_ok=True)  # Xóa tệp do chính lượt tải này tạo ra.
        raise  # Giữ lỗi ban đầu để FastAPI báo thất bại.
    return record  # Trả bản ghi đã được lưu.


# Nhận các byte PDF theo luồng và chỉ trả 201 sau khi lưu cả tệp lẫn SQLite.
@router.post("", response_model=FileUploadRead, status_code=201)  # Khai báo API tải PDF.
async def upload_pdf(request: Request, user: AuthenticatedUser, db: DbSession, fileName: str = Query(min_length=CONSTANTS.PDF_NAME_MIN_LENGTH, max_length=CONSTANTS.PDF_NAME_MAX_LENGTH)) -> FileUpload:  # Đọc tên gốc do trình duyệt gửi.
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != CONSTANTS.PDF_TYPE:  # Chỉ xử lý yêu cầu có loại PDF.
        raise HTTPException(415, "Chỉ có thể tải tệp PDF.")  # Từ chối kiểu dữ liệu khác.
    if not fileName.lower().endswith(CONSTANTS.PDF_EXTENSION) or any(char in "/\\:" or not char.isprintable() for char in fileName):  # Không chấp nhận đường dẫn hoặc ký tự điều khiển.
        raise HTTPException(422, "Tên tệp PDF không hợp lệ.")  # Trả lỗi trước khi tạo tệp tạm.
    if request.headers.get("content-length", "").isdecimal() and int(request.headers["content-length"]) > CONSTANTS.MAX_PDF_BYTES:  # Kiểm tra sớm khi có dung lượng.
        raise HTTPException(413, f"Tệp vượt quá giới hạn {CONSTANTS.MAX_PDF_MIB} MiB.")  # Từ chối trước khi ghi đĩa.
    CONSTANTS.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)  # Tạo thư mục tài liệu khi tải lần đầu.
    staged: Path | None = None  # Ghi nhớ chính xác tệp tạm của yêu cầu này.
    size = 0  # Đếm số byte thực tế nhận được.
    try:  # Luôn dọn tệp tạm nếu kết nối lỗi hoặc PDF không hợp lệ.
        with NamedTemporaryFile(dir=CONSTANTS.UPLOAD_DIR, suffix=".part", delete=False) as pending:  # Nhận dữ liệu vào một tệp riêng.
            staged = Path(pending.name)  # Lưu đường dẫn để đọc PDF sau khi đóng tệp.
            async for chunk in request.stream():  # Đọc từng phần từ kết nối HTTP.
                size += len(chunk)  # Tính dung lượng dựa trên dữ liệu thật.
                if size > CONSTANTS.MAX_PDF_BYTES:  # Giới hạn cả những yêu cầu không gửi Content-Length.
                    raise HTTPException(413, f"Tệp vượt quá giới hạn {CONSTANTS.MAX_PDF_MIB} MiB.")  # Dừng ghi khi tệp quá lớn.
                pending.write(chunk)  # Ghi trực tiếp xuống đĩa.
        return await run_in_threadpool(store_file, staged, fileName[:-len(CONSTANTS.PDF_EXTENSION)], size, user.id, db)  # Xác minh PDF, ghi để SQLite xác nhận và trả metadata.
    finally:  # Dọn phần tạm khi thành công, lỗi hoặc ngắt kết nối.
        if staged is not None:  # Kiểm tra lượt tải đã tạo tệp tạm.
            staged.unlink(missing_ok=True)  # Khi thành công, tệp đã được đổi sang tên chính thức.


# Trả danh sách PDF đã lưu của tài khoản hiện tại.
@router.get("", response_model=list[FileUploadRead])  # Khai báo API đọc danh sách.
def list_uploads(user: AuthenticatedUser, db: DbSession) -> list[FileUpload]:  # Không nhận mã người dùng từ query.
    query = select(FileUpload).where(FileUpload.userID == user.id).order_by(FileUpload.creteAt, FileUpload.id)  # Hiển thị tệp cũ nhất trước, dùng ID nếu trùng thời gian.
    return list(db.scalars(query))  # Trả các bản ghi do tài khoản này tải lên.


def owned_upload(file_id: int, user_id: int, db: Session) -> FileUpload:
    """Đọc PDF thuộc tài khoản hiện tại và dùng cùng lỗi cho các tệp khác."""
    record = db.scalar(select(FileUpload).where(FileUpload.id == file_id, FileUpload.userID == user_id))
    if record is None:  # Dùng cùng phản hồi cho tệp không tồn tại và tệp của người khác.
        raise HTTPException(404, "Không tìm thấy tệp PDF.")  # Không tiết lộ tệp của tài khoản khác.
    return record


def upload_path(record: FileUpload) -> Path:
    """Lấy đường dẫn gốc từ bản ghi đã xác minh trên server."""
    root = CONSTANTS.UPLOAD_DIR.resolve()
    path = (root / record.fileNameStore).resolve()  # Tìm tệp bằng tên do máy chủ sinh.
    if path.parent != root or not path.is_file():  # Chỉ phục vụ tệp vẫn nằm trong thư mục đã định.
        raise HTTPException(404, "Không tìm thấy tệp PDF trên máy chủ.")  # Báo tệp đã bị di chuyển hoặc thất lạc.
    return path


@router.get("/vector-db", response_model=list[VectorDbJob])
def vector_db_status(user: AuthenticatedUser, db: DbSession) -> list[VectorDbJob]:
    """Đọc tiến độ xử lý của tài khoản cho thư viện PDF."""
    files = db.execute(select(FileUpload.id, FileUpload.fileNameStore).where(FileUpload.userID == user.id)).tuples().all()
    return list_vector_jobs(user.id, files)


@router.get("/{file_id}", response_model=FileUploadRead)
def upload_details(file_id: int, user: AuthenticatedUser, db: DbSession) -> FileUpload:
    """Lấy tên và số trang cho màn hình chọn trang PDF."""
    return owned_upload(file_id, user.id, db)


@router.patch("/{file_id}/role", response_model=FileUploadRead)
def update_upload_roles(file_id: int, data: RoleSelection, user: AuthenticatedUser, db: DbSession) -> FileUpload:
    """Cập nhật vai trò của PDF thuộc tài khoản đang đăng nhập."""
    # Giữ cùng khóa với thao tác xóa để bản ghi còn tồn tại khi lưu.
    with vector_jobs_lock:
        record = owned_upload(file_id, user.id, db)
        record.role = format_roles(data.roles)
        db.commit()
    return record


@router.post("/{file_id}/vector-db", status_code=202, response_model=VectorDbJob)
def start_vector_db(file_id: int, data: CreateVectorDb, user: AuthenticatedUser, db: DbSession) -> VectorDbJob:
    """Xác minh PDF và các trang bị loại trước khi đưa vào hàng chờ."""
    record = owned_upload(file_id, user.id, db)
    file_name = record.fileName + record.extention
    if data.fileName != file_name:
        raise HTTPException(409, "Tên tệp gửi lên không khớp với PDF đã lưu.")

    excluded = set(data.excludedPages)
    if any(page > record.pages for page in excluded):
        raise HTTPException(422, "Số trang cần bỏ qua vượt quá số trang của PDF.")
    if len(excluded) == record.pages:
        raise HTTPException(422, "Hãy giữ ít nhất một trang để xử lý.")

    return _queue_owned_pdf(record, excluded)


@router.post("/{file_id}/vector-db/resume", status_code=202, response_model=VectorDbJob)
def resume_vector_db(file_id: int, user: AuthenticatedUser, db: DbSession) -> VectorDbJob:
    """Tiếp tục từ các file đã lưu của PDF thuộc tài khoản hiện tại."""
    return _queue_owned_pdf(owned_upload(file_id, user.id, db), None)


def _queue_owned_pdf(record: FileUpload, excluded: set[int] | None) -> VectorDbJob:
    """Gắn PDF đã xác minh với công việc chạy nền."""
    # Dùng đường dẫn từ bản ghi đã kiểm tra quyền thay cho tên Client gửi.
    try:
        job = queue_vector_job(record.userID, record.id, upload_path(record), excluded)
    except FileNotFoundError:
        raise HTTPException(404, "Không tìm thấy tệp PDF trên máy chủ.") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    if job is None:
        raise HTTPException(409, "PDF này đang được xử lý.")
    return job


@router.get("/{file_id}/content", response_class=FileResponse)
def view_upload(file_id: int, user: AuthenticatedUser, db: DbSession) -> FileResponse:
    """Cung cấp PDF gốc để trình duyệt mở tệp hoặc tự dựng ảnh."""
    record = owned_upload(file_id, user.id, db)
    return FileResponse(upload_path(record), media_type=CONSTANTS.PDF_TYPE, filename=record.fileName + record.extention, content_disposition_type="inline")


# Xóa bản ghi của chủ sở hữu và đưa PDF ra khỏi nơi lưu sau khi xác nhận giao dịch.
@router.delete("/{file_id}", status_code=204, response_class=Response)  # Trả phản hồi rỗng khi xóa thành công.
def delete_upload(file_id: int, user: AuthenticatedUser, db: DbSession) -> Response:  # Chỉ nhận ID PDF từ trình duyệt.
    # Giữ cùng khóa với hàng chờ để PDF đang được xử lý không bị xóa.
    with vector_jobs_lock:
        if is_vector_job_active(user.id, file_id):
            raise HTTPException(409, "Hãy chờ xử lý vector xong rồi xóa PDF.")
        stored_name = db.scalar(select(FileUpload.fileNameStore).where(FileUpload.id == file_id, FileUpload.userID == user.id))
        if stored_name is not None and completed_vector_step(stored_name):
            raise HTTPException(409, "PDF đã có kết quả Step 01 và được giữ để tiếp tục xử lý.")
        response = delete_owned_upload(file_id, user.id, db)
        forget_vector_job(user.id, file_id)
        return response


def delete_owned_upload(file_id: int, user_id: int, db: Session) -> Response:
    """Xóa PDF và khôi phục tệp nếu giao dịch không thành công."""
    root = CONSTANTS.UPLOAD_DIR.resolve()  # Xác định thư mục PDF trước khi thao tác trên đĩa.
    staged = root / f".delete-{user_id}-{file_id}.tmp"  # Dùng cùng tên tạm nếu chủ sở hữu cần thử lại.
    restore_target = None  # Giữ tên gốc nếu cần phục hồi PDF khi ghi SQLite thất bại.
    try:  # Giữ giao dịch mở trong lúc đưa tệp khỏi tên chính thức.
        command = delete(FileUpload).where(FileUpload.id == file_id, FileUpload.userID == user_id)  # Khóa ghi SQLite và lọc theo chủ sở hữu.
        stored_name = db.execute(command.returning(FileUpload.fileNameStore)).scalar_one_or_none()  # Lấy tên trên đĩa từ chính bản ghi bị xóa.
        if stored_name is None and not staged.is_file():  # Chỉ thử dọn tệp tạm gắn với đúng tài khoản.
            raise HTTPException(404, "Không tìm thấy tệp PDF.")  # Giữ riêng tư thông tin của tài khoản khác.
        if staged.is_symlink() or staged.is_dir():  # Chỉ thao tác với tệp tạm do máy chủ tạo.
            raise OSError("Đường dẫn tạm của PDF không hợp lệ.")  # Dừng nếu đường dẫn trỏ sai loại tệp.
        if stored_name is not None:  # Lượt xóa này có bản ghi PDF trong SQLite.
            name = CONSTANTS.STORED_PDF_NAME.fullmatch(stored_name)  # Kiểm tra tên có đúng định dạng lưu trên máy chủ.
            if name is None or name[1] != str(user_id):  # Đối chiếu userID trong tên với tài khoản đăng nhập.
                raise HTTPException(409, "Tên tệp trên máy chủ không khớp với tài khoản của bạn.")  # Dừng trước khi đụng tới tệp trên đĩa.
            target = root / stored_name  # Mở đúng đường dẫn từ bản ghi đã kiểm tra.
            if target.parent != root or target.is_symlink() or target.is_dir():  # Giới hạn thao tác trong thư mục PDF.
                raise OSError("Đường dẫn lưu PDF không hợp lệ.")  # Giữ bản ghi nếu vị trí lưu sai.
            if staged.is_file():  # Lượt xóa trước đã chuyển tên nhưng chưa ghi SQLite.
                if target.exists():  # Kiểm tra tránh ghi đè khi cả hai tệp cùng tồn tại.
                    raise OSError("Tệp gốc và tệp tạm cùng tồn tại.")  # Giữ cả hai tệp để kiểm tra.
                restore_target = target  # Có thể phục hồi từ tên tạm đang có.
            else:  # Lượt xóa mới cần chuyển PDF sang tên tạm.
                try:  # Giữ khả năng phục hồi tệp nếu SQLite không ghi được.
                    target.rename(staged)  # Đưa PDF ra khỏi tên mà API phục vụ.
                    restore_target = target  # Ghi lại tên gốc sau khi chuyển thành công.
                except FileNotFoundError:  # Xử lý bản ghi cũ có tệp đã thất lạc.
                    pass  # Tiếp tục xóa metadata của tệp đã mất.
        db.commit()  # Xác nhận xóa bản ghi sau khi PDF đã rời vị trí chính thức.
    except Exception as error:  # Phục hồi tệp và bản ghi nếu một bước chưa hoàn tất.
        try:  # Giữ khóa ghi trong lúc trả lại tên PDF.
            if restore_target is not None:  # Chỉ phục hồi tệp đã được chuyển đi.
                staged.rename(restore_target)  # Đưa PDF về tên gốc trước khi nhả giao dịch.
        finally:  # Luôn kết thúc giao dịch đang mở.
            db.rollback()  # Giữ nguyên bản ghi khi không thể hoàn tất thao tác.
        if isinstance(error, (OSError, SQLAlchemyError)):  # Báo lỗi đĩa hoặc SQLite bằng thông báo của ứng dụng.
            logger.exception("Không thể xóa bản ghi hoặc di chuyển PDF %s.", file_id)  # Giữ chi tiết để kiểm tra trên máy chủ.
            raise HTTPException(500, "Không xóa được tệp PDF. Hãy thử lại.") from error  # Cho phép thử lại từ hộp thoại.
        raise  # Giữ các lỗi HTTP đã được xác định.
    try:  # Dọn nội dung PDF khỏi đĩa trước khi xác nhận thành công.
        staged.unlink(missing_ok=True)  # Xóa tệp tạm của tài khoản và ID này.
    except OSError as error:  # Cho phép chủ sở hữu thử lại bước xóa tệp tạm.
        logger.exception("Chưa dọn được tệp PDF tạm %s.", staged)  # Ghi rõ tệp còn cần dọn trên máy chủ.
        raise HTTPException(500, "Chưa xóa được nội dung PDF trên máy chủ. Hãy thử lại.") from error  # Giữ dòng PDF trên giao diện đến khi xóa xong.
    return Response(status_code=204)  # Báo giao diện bỏ PDF khỏi danh sách.
