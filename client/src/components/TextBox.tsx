import type { ComponentProps } from 'react' // Dùng các thuộc tính nhập liệu của HTML.

type TextBoxProps = ComponentProps<'input'> & { id: string; label: string; __id: string } // Nhận nhãn gắn với một ô nhập.

// Hiển thị ô nhập một dòng có nhãn.
export default function TextBox({ id, label, className, __id: semanticId, ...props }: TextBoxProps) { // Dùng cho số điện thoại và mật khẩu.
  return ( // Gom nhãn với ô nhập trong một trường.
    <div __id={semanticId + '-field'} className="field">{/* Căn lề và khoảng cách của trường. */}
      <label __id={semanticId + '-label'} htmlFor={id}>{label}</label>{/* Gắn nhãn với ô nhập. */}
      <input {...props} __id={semanticId} id={id} className={['field-control', className].filter(Boolean).join(' ')} />{/* Giữ hành vi nhập và kiểm tra HTML. */}
    </div> // Kết thúc trường nhập.
  ) // Trả giao diện ô nhập.
} // Kết thúc component ô nhập.
