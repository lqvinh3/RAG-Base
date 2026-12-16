from sqlalchemy.orm import DeclarativeBase  # Nhập lớp nền cho ánh xạ khai báo.


class Base(DeclarativeBase):  # Gom thông tin các bảng để tạo cơ sở dữ liệu.
    pass  # Các thực thể sẽ tự đăng ký vào metadata của lớp này.
