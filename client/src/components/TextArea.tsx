import type { ComponentProps } from 'react' // Dùng thuộc tính của ô nhập nhiều dòng.

// Hiển thị ô nhập nhiều dòng với kiểu nhập liệu chung.
export default function TextArea({ className, __id: semanticId, ...props }: ComponentProps<'textarea'> & { __id: string }) { // Nơi sử dụng đặt nhãn và số dòng phù hợp.
  return <textarea {...props} __id={semanticId} className={['field-control', 'text-area', className].filter(Boolean).join(' ')} /> // Giữ giá trị, sự kiện và kiểm tra của ô HTML.
} // Kết thúc component ô nhập nhiều dòng.
