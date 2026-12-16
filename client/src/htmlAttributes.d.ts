import 'react' // Mở rộng thuộc tính HTML của React cho mã nhận diện phần tử.

declare module 'react' { // Cho phép dùng __id trên các thẻ HTML và liên kết của router.
  interface HTMLAttributes<T> { // Giữ nguyên thuộc tính HTML có sẵn của từng thẻ.
    __id?: string // Nhận tên mô tả chức năng của phần tử.
  } // Kết thúc khai báo thuộc tính dùng chung.
} // Kết thúc mở rộng kiểu React.
