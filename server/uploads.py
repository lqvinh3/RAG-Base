import re  # Chuẩn hóa tên dùng để ghi tệp trên máy chủ.
from contextlib import ExitStack, closing
from datetime import datetime, timedelta, timezone  # Sinh tên tệp theo mốc UTC và xử lý trùng mili giây.
from logging import getLogger  # Ghi lỗi dọn tệp tạm trên máy chủ.
from pathlib import Path  # Thao tác với thư mục PDF và tệp tạm.
from shutil import rmtree
from sqlite3 import Error as SQLiteError, connect
from tempfile import NamedTemporaryFile  # Tạo tệp tạm riêng cho từng lượt tải.

from uuid import UUID

from chromadb.errors import ChromaError, NotFoundError
from fastapi import APIRouter, HTTPException, Query, Request, Response  # Khai báo các API và phản hồi PDF.
from fastapi.concurrency import run_in_threadpool  # Tách xử lý PDF và SQLite khỏi vòng lặp HTTP.
from fastapi.responses import FileResponse  # Trả PDF theo luồng thay vì giữ cả tệp trong bộ nhớ.
from pypdf import PdfReader  # Đọc PDF và xác minh số trang trên máy chủ.
from pypdf.errors import PdfReadError  # Nhận biết PDF hỏng hoặc không đọc được.
from sqlalchemy import func, select  # So sánh tên tệp và đọc bản ghi.
from sqlalchemy.exc import SQLAlchemyError  # Xử lý lỗi giao dịch SQLite.
from sqlalchemy.orm import Session  # Khai báo kiểu phiên SQLite.

from auth import AuthenticatedUser, DbSession  # Lấy chủ sở hữu từ JWT hợp lệ.
from chat_with_rag_handle.chat_handle import archive_file_chat_sources
from chat_with_rag_handle.secure import secure
from create_vector_db_handle.create_vector_db_handle import (
    forget_vector_job, is_vector_job_active, list_vector_jobs, queue_vector_job, vector_jobs_lock,
)
from create_vector_db_handle.step_05_save_vt_db_chromadb import (
    chroma_lock, chroma_sqlite_path, chroma_store_exists, open_chroma_store, vector_collection_name,
)
from constants.constants import CONSTANTS  # Dùng tham số và đường dẫn PDF chung.
from database import attach_user_chat  # Gắn SQLite chat để cập nhật các trích dẫn.
from ORM.ORM_user import User  # Tra tệp chat của chủ sở hữu PDF.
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


def _reject_duplicate_pdf(db: Session, original: str) -> None:
    """Chặn cặp tên gốc và đuôi PDF đã có trong fileUpload."""
    duplicate = select(FileUpload.id).where(
        FileUpload.fileName == original,
        func.lower(FileUpload.extention) == CONSTANTS.PDF_EXTENSION,
    ).limit(1)
    if db.scalar(duplicate) is not None:
        raise HTTPException(409, "File đã tồn tại. Hãy chọn file khác.")


# Chuyển tệp tạm sang tên chính thức và ghi bản ghi cùng chủ sở hữu.
def store_file(staged: Path, original: str, byte_count: int, user_id: int, db: Session) -> FileUpload:  # Hoàn tất hai bước lưu.
    pages = read_page_count(staged)  # Tính số trang trước khi cấp tên chính thức.
    safe_stem = re.sub(r"[^\w -]", "_", original).strip(" _-")[:80].rstrip() or "tai_lieu"  # Loại ký tự đường dẫn và giới hạn tên trên đĩa.
    moment = datetime.now(timezone.utc)  # Dùng chung một thời điểm cho tên tệp và SQLite.
    destination: Path | None = None  # Chỉ dọn tên mà lượt tải này đã giữ chỗ.
    try:
        # Khóa ghi từ lúc kiểm tra lại đến khi lưu để hai lượt tải đồng thời không cùng tạo bản ghi.
        db.rollback()
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _reject_duplicate_pdf(db, original)
        while True:  # Tìm tên lưu chưa bị dùng cùng mili giây.
            stamped = format_stamp(moment)
            stored_name = f"{safe_stem}__U_{user_id}_{stamped}{CONSTANTS.PDF_EXTENSION}"
            candidate = CONSTANTS.UPLOAD_DIR / stored_name
            try:
                with candidate.open("xb"):  # Giữ chỗ tên mà không ghi đè tệp hiện tại.
                    destination = candidate
                break
            except FileExistsError:
                moment += timedelta(milliseconds=1)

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
            if destination is not None:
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
    secure.limit_account(request, user.id, "upload")
    original = fileName[:-len(CONSTANTS.PDF_EXTENSION)]
    await run_in_threadpool(_reject_duplicate_pdf, db, original)  # Báo sớm trước khi ghi tệp tạm.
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
        return await run_in_threadpool(store_file, staged, original, size, user.id, db)  # Xác minh PDF, ghi để SQLite xác nhận và trả metadata.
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
    if record.deletion_pending:
        raise HTTPException(409, "PDF đang chờ xóa. Hãy hoàn tất thao tác xóa.")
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
    files = db.execute(select(FileUpload.id, FileUpload.fileNameStore).where(
        FileUpload.userID == user.id, FileUpload.deletion_segment_ids.is_(None),
    )).tuples().all()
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
        new_role = format_roles(data.roles)
        if new_role != record.role:
            attach_user_chat(db, user)  # Gắn lịch sử riêng trước khi lưu quyền cũ.
            archive_file_chat_sources(record, db)
            record.role = new_role
            db.commit()
    return record


@router.post("/{file_id}/vector-db", status_code=202, response_model=VectorDbJob)
def start_vector_db(file_id: int, data: CreateVectorDb, user: AuthenticatedUser, db: DbSession, request: Request) -> VectorDbJob:
    """Xác minh PDF và các trang bị loại trước khi đưa vào hàng chờ."""
    secure.limit_account(request, user.id, "vector")
    # Xác minh bản ghi và đưa vào hàng chờ trong cùng khóa với thao tác xóa.
    with vector_jobs_lock:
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
def resume_vector_db(file_id: int, user: AuthenticatedUser, db: DbSession, request: Request) -> VectorDbJob:
    """Tiếp tục từ các file đã lưu của PDF thuộc tài khoản hiện tại."""
    secure.limit_account(request, user.id, "vector")
    with vector_jobs_lock:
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


def _remove_directory(root: Path, name: str) -> None:
    """Xóa đúng thư mục con của PDF hoặc chỉ mục ChromaDB đã được xác định."""
    root = root.resolve()
    target = root / name
    if target.parent != root or target.resolve() != target or target.is_symlink() or target.is_junction():
        raise OSError("Thư mục cần xóa không nằm trong vùng lưu dữ liệu.")
    try:
        rmtree(target)
    except FileNotFoundError:
        pass  # Lần trước đã dọn thư mục này.


def _delete_pdf_vectors(record: FileUpload, db: Session) -> None:
    """Xóa collection qua ChromaDB và dọn các tệp chỉ mục còn lại."""
    file_key = Path(record.fileNameStore).stem
    collection_name = vector_collection_name(file_key)
    with chroma_lock:
        with ExitStack() as resources:
            store = resources.enter_context(open_chroma_store()) if chroma_store_exists() else None
            collection = None
            if store is not None:
                try:
                    collection = store.get_collection(collection_name, embedding_function=None)
                except NotFoundError:
                    pass  # Chưa lập chỉ mục hoặc collection đã được xóa ở lần trước.

            segment_ids = set(record.deletion_segment_ids or [])
            if collection is not None:
                metadata = collection.metadata or {}
                if metadata.get("storedFile") != file_key or metadata.get(CONSTANTS.VECTOR_FILE_ID_KEY, record.id) != record.id:
                    raise ValueError("Collection không khớp với bản ghi PDF.")

                # Ghi nhớ thư mục chỉ mục trước khi ChromaDB xóa liên kết của nó trong SQLite.
                uri = chroma_sqlite_path().resolve().as_uri() + "?mode=ro"
                with closing(connect(uri, uri=True)) as chroma_db:
                    rows = chroma_db.execute(
                        "SELECT id FROM segments WHERE collection = ? AND scope = 'VECTOR'",
                        (str(collection.id),),
                    )
                    segment_ids.update(str(UUID(segment_id)) for (segment_id,) in rows)

            # Giữ trạng thái chờ xóa để lần sau tiếp tục dọn dù collection đã biến mất.
            record.deletion_segment_ids = sorted(segment_ids)
            db.commit()
            if collection is not None and store is not None:
                store.delete_collection(collection_name)

        # Đóng client trước khi xóa HNSW khỏi đĩa để Windows nhả tệp đang mở.
        for segment_id in segment_ids:
            _remove_directory(CONSTANTS.CHROMA_DIR, str(UUID(segment_id)))


@router.delete("/{file_id}", status_code=204, response_class=Response)
def delete_upload(file_id: int, user: AuthenticatedUser, db: DbSession) -> Response:
    """Dọn dữ liệu của PDF thuộc chủ sở hữu và xác nhận sau khi xóa xong."""
    with vector_jobs_lock:
        if is_vector_job_active(user.id, file_id):
            raise HTTPException(409, "Hãy chờ xử lý vector xong rồi xóa PDF.")
        delete_owned_upload(file_id, user, db)
        forget_vector_job(user.id, file_id)
    return Response(status_code=204)


def delete_owned_upload(file_id: int, user: User, db: Session) -> None:
    """Dọn SQLite, ChromaDB và tệp đã tạo, cho phép thử lại nếu lỗi giữa chừng."""
    user_id = user.id
    root = CONSTANTS.UPLOAD_DIR.resolve()
    staged = root / f".delete-{user_id}-{file_id}.tmp"
    try:
        record = db.scalar(select(FileUpload).where(FileUpload.id == file_id, FileUpload.userID == user_id))
        if staged.is_symlink() or staged.is_junction() or staged.is_dir():
            raise OSError("Đường dẫn tạm của PDF không hợp lệ.")
        if record is None:
            # Hỗ trợ những lượt xóa cũ đã xóa bản ghi nhưng còn tệp tạm.
            if staged.is_file():
                staged.unlink()
                return
            raise HTTPException(404, "Không tìm thấy tệp PDF.")

        name = CONSTANTS.STORED_PDF_NAME.fullmatch(record.fileNameStore)
        if name is None or name[1] != str(user_id):
            raise HTTPException(409, "Tên tệp trên máy chủ không khớp với tài khoản của bạn.")
        target = root / record.fileNameStore
        if target.parent != root or target.resolve() != target or target.is_symlink() or target.is_junction() or target.is_dir():
            raise OSError("Đường dẫn lưu PDF không hợp lệ.")

        # Kiểm tra kho chat trước khi dọn PDF và lưu lại quyền của nguồn.
        attach_user_chat(db, user)
        _delete_pdf_vectors(record, db)
        _remove_directory(CONSTANTS.VECTOR_PROCESS_DIR, target.stem)
        target.unlink(missing_ok=True)
        staged.unlink(missing_ok=True)

        # Giữ nguyên câu trả lời và lưu vai trò của nguồn trước khi xóa bản ghi tải lên.
        archive_file_chat_sources(record, db)
        db.delete(record)
        db.commit()
    except (OSError, ChromaError, SQLiteError, SQLAlchemyError, ValueError) as error:
        db.rollback()
        logger.exception("Chưa dọn xong dữ liệu của PDF %s.", file_id)
        raise HTTPException(500, "Chưa xóa xong tài liệu và dữ liệu liên quan. Hãy thử lại.") from error
