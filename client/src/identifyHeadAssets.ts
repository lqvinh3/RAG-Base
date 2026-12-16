// Gắn mã cho style và tệp tải sớm do Vite thêm sau khi HTML đã được tải.
export default function identifyHeadAssets() { // Chỉ theo dõi tài nguyên được chèn vào phần head.
  const head = document.head // Dùng cùng vùng chứa cho bản dev và bản build.

  // Gắn mã dễ hiểu cho những tài nguyên chưa được đánh dấu.
  function identifyPendingAssets() { // Bỏ qua các thẻ đã có mã trong HTML.
    const selector = 'style[data-vite-dev-id]:not([__id]), link[rel="stylesheet"]:not([__id]), link[rel="modulepreload"]:not([__id])' // Chọn tài nguyên Vite thêm vào DOM.
    for (const element of head.querySelectorAll(selector)) { // Đặt mã theo chức năng và tên tệp.
      const source = element.getAttribute('data-vite-dev-id') ?? element.getAttribute('href') ?? '' // Lấy đường dẫn của CSS hoặc module.
      const filename = source.replaceAll('\\', '/').split(/[?#]/, 1)[0].split('/').pop() ?? '' // Bỏ thư mục và tham số làm mới.
      const name = filename.replace(/\.[^.]+$/, '') || 'asset' // Bỏ phần mở rộng để tên ngắn hơn.
      const kind = element.getAttribute('rel') === 'modulepreload' ? 'preload' : 'style' // Phân biệt tệp tải sớm và CSS.
      element.setAttribute('__id', kind === 'style' && name === 'style' ? 'app-theme-style' : 'app-' + kind + '-' + name) // Dùng tên theo chức năng của từng tài nguyên.
    } // Kết thúc đánh dấu tài nguyên mới.
  } // Kết thúc xử lý thẻ được chèn.

  identifyPendingAssets() // Đánh dấu các tài nguyên đã có khi React bắt đầu chạy.
  const observer = new MutationObserver(identifyPendingAssets) // Theo dõi những thẻ được tải thêm.
  observer.observe(head, { childList: true }) // Không theo dõi nội dung React hoặc thay đổi thuộc tính.
  // Ngừng bộ theo dõi cũ khi Vite nạp lại module.
  import.meta.hot?.dispose(() => observer.disconnect()) // Tránh giữ nhiều bộ theo dõi trong quá trình phát triển.
} // Kết thúc đánh dấu tài nguyên trong head.
