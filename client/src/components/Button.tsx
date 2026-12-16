import type { ComponentProps } from 'react' // Giữ các thuộc tính gốc của nút và liên kết.

type ButtonProps = { variant?: 'primary' | 'secondary' | 'danger' | 'text' | 'plain'; compact?: boolean; __id: string } & ( // Chọn kiểu hiển thị chung cho hành động.
  (ComponentProps<'button'> & { href?: never }) | // Dùng nút cho thao tác và gửi biểu mẫu.
  (ComponentProps<'a'> & { href: string }) // Dùng liên kết khi hành động mở một địa chỉ.
) // Kết thúc định nghĩa thuộc tính.

// Hiển thị nút hành động hoặc liên kết có cùng kiểu giao diện.
export default function Button({ variant = 'primary', compact, className, __id: semanticId, ...props }: ButtonProps) { // Mặc định dùng nút xanh.
  const classes = ['button', 'button-' + variant, compact && 'button-compact', className].filter(Boolean).join(' ') // Ghép kiểu chung và kiểu riêng của trang.
  if (typeof props.href === 'string') return <a {...props} __id={semanticId} className={classes} /> // Mở URL bằng liên kết gốc.
  return <button {...props} __id={semanticId} type={props.type ?? 'button'} className={classes} /> // Chỉ gửi biểu mẫu khi nơi dùng chỉ định submit.
} // Kết thúc component nút.
