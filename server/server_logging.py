"""Ghi nhật ký server theo ngày bằng giờ địa phương của máy chủ."""

import logging
from datetime import datetime
from pathlib import Path
from traceback import walk_tb
from types import TracebackType

from constants.constants import CONSTANTS


def _error_location(trace: TracebackType | None) -> tuple[str, str] | None:
    """Lấy tệp và hàm gần lỗi nhất trong mã server, kể cả khi lỗi đi qua thư viện."""
    if trace is None:
        return None

    location = None
    for frame, _ in walk_tb(trace):
        code = frame.f_code
        path = Path(code.co_filename)
        if path.is_relative_to(CONSTANTS.SERVER_DIR) and "site-packages" not in path.parts:
            location = (path.name, code.co_name)
    return location


def error_log_fields(error: BaseException) -> dict[str, tuple[str, str] | None]:
    """Đính kèm vị trí lỗi mà không đưa nội dung exception vào bản ghi."""
    return {"error_location": _error_location(error.__traceback__)}


class DailyLogHandler(logging.Handler):
    """Ghi từng bản tin vào tệp khớp với ngày tạo bản tin đó."""

    def emit(self, record: logging.LogRecord) -> None:
        # Dùng thời điểm của record để chuyển tệp đúng ngày, kể cả qua nửa đêm.
        try:
            timestamp = datetime.fromtimestamp(record.created)
            location = getattr(record, "error_location", None)
            if location is None and record.exc_info:
                location = _error_location(record.exc_info[2])
            filename, function = location or (record.filename, record.funcName)
            heading = f"{timestamp:%H:%M:%S}-{filename} -> {function}"
            message = record.getMessage().rstrip()
            if record.exc_info and record.exc_info[0] is not None:
                message += f" ({record.exc_info[0].__name__})"
            path = CONSTANTS.LOG_DIR / f"log_{timestamp:%Y_%m_%d}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as log_file:
                log_file.write(f"{heading}\n{message}\n\n")
        except Exception:
            # Lỗi ghi log không làm gián đoạn luồng xử lý của server.
            self.handleError(record)


_daily_log_handler = DailyLogHandler(logging.INFO)


def get_server_logger(name: str) -> logging.Logger:
    """Dùng chung bộ ghi tệp cho các logger của ứng dụng."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    # Giữ cảnh báo trên terminal khi ứng dụng chưa cấu hình logger cho terminal.
    if not logger.hasHandlers() and logging.lastResort is not None:
        logger.addHandler(logging.lastResort)
    logger.addHandler(_daily_log_handler)
    return logger
