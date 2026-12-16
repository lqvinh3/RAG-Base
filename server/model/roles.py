from enum import IntEnum  # Dùng số nguyên ổn định cho các vai trò.


class Role(IntEnum):  # Khai báo mã role giống phía React.
    admin = 1  # Mã vai trò quản trị.
    sale = 2  # Mã vai trò bán hàng.
    customer = 3  # Mã vai trò khách hàng.
    accounting = 4  # Mã vai trò kế toán.


USER_ROLE_CHECK = "role IN (" + ", ".join(str(role.value) for role in Role) + ")"  # Sinh ràng buộc SQLite từ chính các mã role.
