from collections.abc import Iterable

from constants.constants import CONSTANTS, Role  # Giữ đường dẫn import cũ cho các module đang dùng.

USER_ROLE_CHECK = CONSTANTS.USER_ROLE_CHECK  # Ràng buộc được sinh từ role trong constants.py.

def format_roles(roles: Iterable[Role]) -> str:
    """Sắp xếp, bỏ mã trùng rồi lưu role theo dạng 1 | 2 | 3."""
    return CONSTANTS.ROLE_SEPARATOR.join(str(role.value) for role in sorted(set(roles)))


def parse_roles(value: str) -> list[Role]:
    """Đọc lại các mã role từ chuỗi đã lưu trong SQLite."""
    return [Role(int(code)) for code in value.split("|") if code.strip()]


__all__ = ["Role", "USER_ROLE_CHECK", "format_roles", "parse_roles"]
