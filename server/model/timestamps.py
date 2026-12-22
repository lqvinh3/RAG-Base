from datetime import datetime, timezone  # Lấy thời gian UTC để lưu nhất quán.
from sqlalchemy import String  # Lưu mốc thời gian đúng định dạng chuỗi.
from sqlalchemy.orm import Mapped, mapped_column  # Khai báo các cột dùng chung trong ORM.

from constants.constants import CONSTANTS  # Dùng chung định dạng và độ dài mốc thời gian.


# Định dạng một mốc UTC theo quy ước của cơ sở dữ liệu.
def format_stamp(value: datetime) -> str:  # Nhận thời điểm có múi giờ để tạo chuỗi.
    utc = value.astimezone(timezone.utc)  # Đổi mốc thời gian sang UTC.
    return utc.strftime(CONSTANTS.STAMP_FORMAT) + f"{utc.microsecond // 1000:03d}"  # Ghi giờ 24 tiếng và mili giây.


# Trả mốc UTC hiện tại khi SQLAlchemy thêm hoặc sửa bản ghi.
def utc_stamp() -> str:  # Sinh timestamp tự động cho ORM.
    return format_stamp(datetime.now(timezone.utc))  # Định dạng thời gian lúc thực hiện thao tác.


class Timestamps:  # Bổ sung các cột thời gian cho mọi bảng ứng dụng.
    creteAt: Mapped[str] = mapped_column(String(CONSTANTS.STAMP_LENGTH), default=utc_stamp)  # Ghi thời điểm thêm bản ghi.
    updateAt: Mapped[str] = mapped_column(String(CONSTANTS.STAMP_LENGTH), default=utc_stamp, onupdate=utc_stamp)  # Tự cập nhật mỗi lần ORM sửa bản ghi.
