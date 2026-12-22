export const ROLE = Object.freeze({ // Giữ các mã role đồng nhất với enum Python.
  admin: 1, // Mã vai trò quản trị.
  sale: 2, // Mã vai trò bán hàng.
  customer: 3, // Mã vai trò khách hàng.
  accounting: 4, // Mã vai trò kế toán.
} as const) // Giữ nguyên kiểu số cụ thể của từng mã.

export type RoleId = (typeof ROLE)[keyof typeof ROLE] // Chỉ nhận một trong bốn mã đã khai báo.

export const ROLE_LABELS: Record<RoleId, string> = { // Đặt nhãn tiếng Việt cho biểu mẫu và tài khoản.
  [ROLE.admin]: 'Quản trị', // Nhãn cho admin.
  [ROLE.sale]: 'Bán hàng', // Nhãn cho sale.
  [ROLE.customer]: 'Khách hàng', // Nhãn cho customer.
  [ROLE.accounting]: 'Kế toán', // Nhãn cho accounting.
} // Kết thúc các nhãn vai trò.

// Ghép đầy đủ tên vai trò cạnh số điện thoại và dưới tên PDF.
export function formatRoleNames(roles: readonly RoleId[]): string {
  return roles.map((role) => ROLE_LABELS[role]).join(' | ') || 'Chưa chọn vai trò'
}
