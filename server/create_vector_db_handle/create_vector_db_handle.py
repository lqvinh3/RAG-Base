import asyncio
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import RLock

from constants.constants import CONSTANTS
from model.schemas import VectorDbJob
from server_logging import get_server_logger

from .step_01_process_pdf_indent import process_pdf_indent
from .step_02_DanhGia_Evaluate_EachPagePDF import step_02_DanhGia_Evaluate_EachPagePDF
from .step_03_structure_PDF import step_03_structure_PDF
from .step_04_flatten_json_to_store_vectorDB import step_04_flatten_json_to_store_vectorDB
from .step_05_save_vt_db_chromadb import read_vector_progress, save_vt_db_chromadb


logger = get_server_logger(__name__)
vector_jobs_lock = RLock()
jobs: dict[tuple[int, int], VectorDbJob] = {}
# Chạy PyMuPDF tuần tự trong một luồng nền và giữ API phản hồi ngay.
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vector-db")


def _create_output_dir(stored_name: str) -> Path:
    """Tạo ngay thư mục kết quả theo tên tệp đã lưu."""
    destination = CONSTANTS.VECTOR_PROCESS_DIR / Path(stored_name).stem
    if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
        raise ValueError("Thư mục kết quả vector không hợp lệ.")
    destination.mkdir(parents=True, exist_ok=True)
    return destination


def _vector_checkpoint(stored_name: str) -> tuple[int, int | None, int | None]:
    """Đọc bước đã hoàn thành và số chunk đã lưu từ dữ liệu trên đĩa."""
    destination = CONSTANTS.VECTOR_PROCESS_DIR / Path(stored_name).stem
    if destination.is_symlink():
        return 0, None, None
    artifacts = (
        (CONSTANTS.INDENT_PDF, CONSTANTS.INDENT_JSON),
        (CONSTANTS.EVALUATION_FILE,),
        (f"{CONSTANTS.STRUCTURE_PREFIX}{destination.name}.json",),
        (CONSTANTS.FLATTEN_OUTPUT_NAME,),
    )
    # Các bước ghi file cuối bằng thay thế nguyên tử sau khi xử lý hoàn tất.
    for finished, names in enumerate(artifacts):
        paths = (destination / name for name in names)
        try:
            if not all(path.is_file() and path.stat().st_size > 0 for path in paths):
                return finished, None, None
        except OSError:
            return finished, None, None

    # Step 04 tạo JSON. Step 05 hoàn tất khi tất cả chunk đã được đánh dấu sau khi lưu.
    try:
        saved, total = read_vector_progress(destination / CONSTANTS.FLATTEN_OUTPUT_NAME)
    except (OSError, ValueError):
        return 4, None, None
    return (5 if saved == total else 4), saved, total


def completed_vector_step(stored_name: str) -> int:
    """Trả mốc cuối đã lưu để quyết định bước nào cần chạy tiếp."""
    return _vector_checkpoint(stored_name)[0]


def _checkpoint_percent(step: int, saved: int | None = None, total: int | None = None) -> int:
    """Giữ mốc Step 01–03 và tính phần trăm Step 05 theo số chunk."""
    start = CONSTANTS.VECTOR_STEP_PERCENT[step]
    if step == 4 and saved is not None and total:
        end = CONSTANTS.VECTOR_STEP_PERCENT[5]
        return min(end - 1, start + (end - start) * saved // total)
    return start


def create_vector_db_process(
    pdf_path: Path, file_id: int, excluded_pages: set[int] | None, report: Callable[[int, str], None],
) -> Path:
    """Mở một event loop cho công việc được gọi từ luồng nền đồng bộ."""
    return asyncio.run(_create_vector_db_process(pdf_path, file_id, excluded_pages, report))


async def _create_vector_db_process(
    pdf_path: Path, file_id: int, excluded_pages: set[int] | None, report: Callable[[int, str], None],
) -> Path:
    """Ghi kết quả tại chỗ và chạy tiếp từ bước đầu tiên còn thiếu."""
    destination = _create_output_dir(pdf_path.name)
    finished = completed_vector_step(pdf_path.name)
    indent = destination / CONSTANTS.INDENT_JSON
    evaluation = destination / CONSTANTS.EVALUATION_FILE
    structure = destination / f"{CONSTANTS.STRUCTURE_PREFIX}{destination.name}.json"
    output = destination / CONSTANTS.FLATTEN_OUTPUT_NAME
    percent = CONSTANTS.VECTOR_STEP_PERCENT

    # Step 01 khóa danh sách trang đã chọn khi ghi đủ cả PDF và JSON.
    if finished < 1:
        if excluded_pages is None:
            raise ValueError("Cần chọn trang trước khi thực hiện Step 01.")
        report(percent[0], "Đang phân cụm trang PDF")
        indent_range = percent[1] - percent[0] - 1
        process_pdf_indent(
            pdf_path, output_dir=destination, excluded_pages=excluded_pages,
            on_page=lambda done, total: report(percent[0] + indent_range * done // total, f"Đã phân cụm {done}/{total} trang"),
        )
    if finished < 2:
        report(percent[1], "Đã xong Step 01. Đang đánh giá cấu trúc")
        await step_02_DanhGia_Evaluate_EachPagePDF(indent)
    if finished < 3:
        report(percent[2], "Đã xong Step 02. Đang đọc nội dung")
        structure_range = percent[3] - percent[2] - 1
        await step_03_structure_PDF(
            indent, evaluation,
            on_page=lambda done, total: report(percent[2] + structure_range * done // total, f"Đã đọc {done}/{total} trang"),
        )
    if finished < 4:
        report(percent[3], "Đã xong Step 03. Đang ghi Step 04")
        step_04_flatten_json_to_store_vectorDB(structure, file_id=file_id)
    if finished < 5:
        report(percent[4], "Đang tạo embedding và lưu vào ChromaDB")
        await save_vt_db_chromadb(
            output, file_id=file_id,
            on_progress=lambda saved, total: report(
                _checkpoint_percent(4, saved, total), "Đang tạo embedding và lưu vào ChromaDB",
            ),
        )
    return output


def is_vector_job_active(user_id: int, file_id: int) -> bool:
    """Kiểm tra lượt xử lý đang chờ hoặc đang chạy của tệp."""
    with vector_jobs_lock:
        job = jobs.get((user_id, file_id))
        return job is not None and job.status in ("queued", "running")


def _completed_job(file_id: int, saved: int | None, total: int | None) -> VectorDbJob:
    """Tạo trạng thái hoàn tất sau khi các chunk được lưu vào ChromaDB."""
    return VectorDbJob(
        fileId=file_id, status="completed", completedStep=5, percent=CONSTANTS.VECTOR_STEP_PERCENT[5],
        message="Đã lưu dữ liệu vector vào ChromaDB", savedChunks=saved, totalChunks=total,
    )


def list_vector_jobs(user_id: int, files: Iterable[tuple[int, str]]) -> list[VectorDbJob]:
    """Đọc tiến độ từ cả file trên đĩa và công việc đang chạy của tài khoản."""
    result = []
    with vector_jobs_lock:
        for file_id, stored_name in files:
            step, saved, total = _vector_checkpoint(stored_name)
            percent = _checkpoint_percent(step, saved, total)
            current = jobs.get((user_id, file_id))
            if step == 5:
                result.append(_completed_job(file_id, saved, total))
            elif current is not None and current.status != "completed":
                # Khi chạy, hiển thị cả tiến độ trong bước và số chunk đã ghi.
                if current.status in ("queued", "running"):
                    percent = max(percent, current.percent)
                result.append(current.model_copy(update={
                    "completedStep": step, "percent": percent, "savedChunks": saved, "totalChunks": total,
                }))
            elif step:
                result.append(VectorDbJob(
                    fileId=file_id, status="paused", completedStep=step, percent=percent,
                    savedChunks=saved, totalChunks=total,
                    message=f"Đã xong Step {step:02d}. Bấm Tiếp tục để xử lý bước sau.",
                ))
    return result


def forget_vector_job(user_id: int, file_id: int) -> None:
    """Bỏ trạng thái khỏi danh sách sau khi PDF được xóa."""
    with vector_jobs_lock:
        jobs.pop((user_id, file_id), None)


def queue_vector_job(
    user_id: int, file_id: int, pdf_path: Path, excluded_pages: set[int] | None,
) -> VectorDbJob | None:
    """Đưa lượt tạo mới hoặc tiếp tục vào hàng chờ và chặn lượt trùng."""
    key = (user_id, file_id)

    # Worker chỉ nhận dữ liệu đã xác minh, không giữ phiên SQLite của yêu cầu HTTP.
    def run() -> None:
        """Cập nhật tiến độ rồi xác nhận kết quả đã ghi ra đĩa."""
        def report(percent: int, message: str) -> None:
            """Thay bản ghi tiến độ để luồng đọc luôn nhận dữ liệu nhất quán."""
            with vector_jobs_lock:
                jobs[key] = VectorDbJob(
                    fileId=file_id, status="running", completedStep=sum(point <= percent for point in CONSTANTS.VECTOR_STEP_PERCENT[1:]),
                    percent=percent, message=message,
                )

        try:
            create_vector_db_process(pdf_path, file_id, excluded_pages, report)
        except Exception:
            logger.exception("Không hoàn tất xử lý vector cho PDF %s.", file_id)
            with vector_jobs_lock:
                step, saved, total = _vector_checkpoint(pdf_path.name)
                jobs[key] = VectorDbJob(
                    fileId=file_id, status="failed", completedStep=step, percent=_checkpoint_percent(step, saved, total),
                    savedChunks=saved, totalChunks=total,
                    message=f"Step {step + 1:02d} gặp lỗi. " + ("Bấm Tiếp tục để thử lại." if step else "Hãy bắt đầu lại."),
                )
        else:
            with vector_jobs_lock:
                _, saved, total = _vector_checkpoint(pdf_path.name)
                jobs[key] = _completed_job(file_id, saved, total)

    with vector_jobs_lock:
        if is_vector_job_active(user_id, file_id):
            return None
        if not pdf_path.is_file():
            raise FileNotFoundError(pdf_path)
        step, saved, total = _vector_checkpoint(pdf_path.name)
        # Tiếp tục dùng kết quả Step 01 để giữ nguyên các trang đã chọn.
        if excluded_pages is None:
            if not step:
                raise ValueError("Chưa có kết quả Step 01. Hãy chọn trang và bắt đầu xử lý.")
            if step == 5:
                return _completed_job(file_id, saved, total)
        elif step:
            raise ValueError("PDF này đã có kết quả. Hãy dùng nút Tiếp tục.")
        _create_output_dir(pdf_path.name)
        queued = VectorDbJob(
            fileId=file_id, status="queued", completedStep=step, percent=_checkpoint_percent(step, saved, total),
            message="Đang chờ xử lý", savedChunks=saved, totalChunks=total,
        )
        jobs[key] = queued
        try:
            executor.submit(run)
        except RuntimeError:
            jobs.pop(key)
            raise
        return queued
