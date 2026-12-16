import type { ComponentProps } from 'react' // Giữ các thuộc tính của bộ chọn HTML.

type Option = { value: string | number; label: string } // Mỗi lựa chọn có giá trị và nhãn hiển thị.
type DropdownProps = ComponentProps<'select'> & { id: string; label: string; __id: string; options: readonly Option[] } // Nhận nhãn và danh sách lựa chọn.

// Hiển thị bộ chọn một giá trị trong biểu mẫu.
export default function Dropdown({ id, label, options, className, __id: semanticId, ...props }: DropdownProps) { // Dùng dữ liệu lựa chọn do trang cung cấp.
  return ( // Gom nhãn với bộ chọn có sẵn của trình duyệt.
    <div __id={semanticId + '-field'} className="field">{/* Dùng chung khoảng cách với ô nhập. */}
      <label __id={semanticId + '-label'} htmlFor={id}>{label}</label>{/* Đặt nhãn cho bộ chọn. */}
      <select {...props} __id={semanticId} id={id} className={['field-control', className].filter(Boolean).join(' ')}>{/* Giữ hành vi bàn phím và biểu mẫu của HTML. */}
        {options.map( // Hiển thị các mục theo thứ tự được truyền vào.
          // Dùng giá trị làm khóa và dữ liệu gửi đi.
          ({ value, label: optionLabel }) => <option key={value} __id={semanticId + '-option-' + value} value={value}>{optionLabel}</option>, // Tạo một mục chọn.
        )}{/* Kết thúc danh sách lựa chọn. */}
      </select>{/* Kết thúc bộ chọn. */}
    </div> // Kết thúc trường chọn.
  ) // Trả giao diện bộ chọn.
} // Kết thúc component danh sách.
