"""Kiểm tra nhật ký theo ngày bằng thư mục tạm."""

from datetime import datetime
from logging import INFO, LogRecord
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from constants.constants import CONSTANTS
from server_logging import DailyLogHandler, error_log_fields, get_server_logger


class ServerLoggingTests(TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory(prefix="server-logging-"))) / "log"
        self.enterContext(patch.object(type(CONSTANTS), "LOG_DIR", self.directory))

    def test_rotates_at_local_midnight_and_formats_each_record(self):
        handler = DailyLogHandler()
        self.addCleanup(handler.close)
        # Mô phỏng ba bản ghi qua nửa đêm bằng giờ địa phương của máy chạy kiểm thử.
        for date, text in [
            (datetime(2026, 12, 25, 15, 50, 30), "Đã khởi động"),
            (datetime(2026, 12, 25, 23, 59, 59), "Kết thúc lượt chat"),
            (datetime(2026, 12, 26, 0, 0, 0), "Đã nhận yêu cầu mới"),
        ]:
            record = LogRecord("app", INFO, "app.py", 1, text, (), None, "lifespan")
            record.created = date.timestamp()
            handler.handle(record)

        self.assertEqual((self.directory / "log_2026_12_25.txt").read_text(encoding="utf-8"),
                         "15:50:30-app.py -> lifespan\nĐã khởi động\n\n"
                         "23:59:59-app.py -> lifespan\nKết thúc lượt chat\n\n")
        self.assertEqual((self.directory / "log_2026_12_26.txt").read_text(encoding="utf-8"),
                         "00:00:00-app.py -> lifespan\nĐã nhận yêu cầu mới\n\n")

    def test_writes_original_error_location_without_raw_exception(self):
        def failed_stage():
            raise RuntimeError("fixture-secret")

        logger = get_server_logger("test.daily_logging")
        get_server_logger("test.daily_logging")
        try:
            failed_stage()
        except RuntimeError as error:
            logger.error("Thao tác thất bại.", extra=error_log_fields(error))

        files = list(self.directory.glob("log_*.txt"))
        self.assertEqual(len(files), 1)
        self.assertRegex(files[0].read_text(encoding="utf-8"),
                         r"^\d{2}:\d{2}:\d{2}-test_server_logging\.py -> failed_stage\nThao tác thất bại\.\n\n$")
