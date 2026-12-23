import { useEffect, useRef, useState } from 'react' // Quản lý lịch sử, bản nháp và hiệu ứng cuộn.
import type { FormEvent, KeyboardEvent } from 'react' // Khai báo sự kiện biểu mẫu và bàn phím.
import { api, errorMessage } from './api' // Gọi API lịch sử và gửi tin nhắn.
import type { Message } from './api' // Dùng kiểu dữ liệu tin nhắn do FastAPI trả.
import Button from './components/Button' // Dùng nút chung khi gửi tin nhắn.
import ChatAnswer from './components/ChatAnswer' // Hiển thị nội dung và nguồn PDF theo nhóm.
import TextArea from './components/TextArea' // Dùng ô nhập nhiều dòng chung.
import { useSession } from './sessionContext' // Dùng phiên đăng nhập giống các trang khác.

// Hiển thị và gửi tin nhắn của tài khoản đang mở.
export default function Chat() { // Router chỉ dựng trang này sau khi xác thực.
  const { request, signingOut } = useSession() // Gắn các yêu cầu vào phiên và chặn thao tác khi đăng xuất.
  const [messages, setMessages] = useState<Message[]>([]) // Giữ tin nhắn đã đọc từ SQLite.
  const [draft, setDraft] = useState('') // Giữ nội dung đang soạn.
  const [error, setError] = useState('') // Hiển thị lỗi đọc hoặc gửi tin nhắn.
  const [loading, setLoading] = useState(true) // Chờ lịch sử trước khi cho gửi.
  const [sending, setSending] = useState(false) // Chặn gửi trùng khi máy chủ đang xử lý.
  const lastMessage = useRef<HTMLDivElement>(null) // Lưu mốc cuối của vùng trò chuyện.
  const busy = loading || sending || signingOut // Khóa ô nhập khi chưa thể gửi.

  // Tải lịch sử khi mở Chat và hủy lượt đọc khi rời trang.
  useEffect(() => { // Dùng access token từ provider thay vì tự khôi phục phiên.
    const controller = new AbortController() // Cho phép hủy lượt tải lịch sử của trang.

    // Đọc lịch sử của tài khoản đã xác thực.
    async function loadHistory() { // Không đọc dữ liệu trong khi chưa có phiên.
      try { // Nhận danh sách tin nhắn từ FastAPI.
        const history = await request((token, signal) => api<Message[]>('/chat', { signal }, token), controller.signal) // Tự làm mới nếu access token hết hạn.
        setMessages(history) // Cập nhật lịch sử đã được xác thực.
      } catch (reason) { // Bỏ qua yêu cầu đã bị hủy.
        if (!(reason instanceof DOMException && reason.name === 'AbortError')) setError(errorMessage(reason)) // Báo lỗi kết nối hoặc lịch sử.
      } finally { // Kết thúc chờ tải khi trang vẫn đang mở.
        if (!controller.signal.aborted) setLoading(false) // Cho phép thao tác sau lượt tải.
      } // Kết thúc tải lịch sử.
    } // Kết thúc hàm tải lịch sử.

    void loadHistory() // Tải lịch sử khi mở trang.
    // Hủy lượt đọc của màn hình này.
    return () => controller.abort() // Bỏ kết quả khi chuyển trang.
  }, [request]) // Không tải lại khi chỉ đổi access token cùng phiên.

  // Cuộn xuống sau khi danh sách tin nhắn thay đổi.
  useEffect(() => { // Theo dõi tin nhắn vừa được tải hoặc gửi.
    lastMessage.current?.scrollIntoView({ block: 'nearest' }) // Đưa tin nhắn cuối vào vùng nhìn.
  }, [messages]) // Chỉ cuộn khi danh sách thay đổi.

  // Gửi bản nháp và cập nhật danh sách sau khi SQLite đã lưu.
  async function sendMessage(event: FormEvent<HTMLFormElement>) { // Điều phối thao tác gửi tin nhắn.
    event.preventDefault() // Giữ nguyên trang hiện tại.
    const text = draft.trim() // Bỏ khoảng trắng dư ở hai đầu.
    if (!text || busy) return // Chỉ gửi khi có nội dung và phiên còn hoạt động.
    setSending(true) // Khóa nút gửi trong lúc máy chủ ghi dữ liệu.
    setError('') // Xóa lỗi của lần gửi trước.
    try { // Gửi dữ liệu với phiên dùng chung.
      const body = JSON.stringify({ text_chat: text }) // Chỉ gửi nội dung, máy chủ tự tìm chủ sở hữu.
      const received = await request((token, signal) => api<Message[]>('/chat', { method: 'POST', body, signal }, token)) // Nhận các tin nhắn hoặc thông báo khi câu hỏi bị chặn.
      setMessages((previous) => [...previous, ...received].slice(-100)) // Hiển thị tối đa 100 tin nhắn gần nhất.
      setDraft('') // Dọn nội dung sau khi gửi thành công.
    } catch (reason) { // Bỏ qua nếu yêu cầu vừa bị hủy khi đăng xuất.
      if (!(reason instanceof DOMException && reason.name === 'AbortError')) setError(errorMessage(reason)) // Báo lỗi và giữ bản nháp khi còn phiên.
    } finally { // Mở lại nút gửi sau khi kết thúc yêu cầu.
      setSending(false) // Kết thúc trạng thái đang gửi.
    } // Kết thúc gửi tin nhắn.
  } // Kết thúc xử lý biểu mẫu chat.

  // Gửi bằng Enter và giữ Shift+Enter để xuống dòng.
  function composerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) { // Giữ thao tác bàn phím của trình soạn tin.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return // Giữ xuống dòng và hỗ trợ bộ gõ.
    event.preventDefault() // Tránh chèn dòng mới khi muốn gửi.
    event.currentTarget.form?.requestSubmit() // Dùng lại luồng gửi của biểu mẫu.
  } // Kết thúc xử lý bàn phím.

  return ( // Hiển thị cuộc trò chuyện mà không lặp lại thanh tài khoản.
    <section __id="chat-page" className="panel chat">{/* Khung trò chuyện. */}
      <header __id="chat-header" className="chat-header"><h1 __id="chat-title">Chat</h1></header>{/* Tiêu đề riêng của trang. */}
      <section __id="chat-history" className="thread" role="log" aria-label="Lịch sử trò chuyện">{/* Vùng cuộn lịch sử tin nhắn. */}
        {loading && <p __id="chat-history-loading" className="empty" role="status">Đang tải lịch sử…</p>}{/* Báo khi đang đọc tin nhắn. */}
        {!loading && messages.length === 0 && <p __id="chat-history-empty" className="empty">Gửi tin nhắn đầu tiên để bắt đầu.</p>}{/* Gợi ý khi chưa có tin nhắn. */}
        {messages.map( // Hiển thị mỗi bản ghi dưới dạng văn bản.
          // Chọn kiểu bong bóng dựa trên vai trò của tin nhắn.
          (message) => ( // Tạo một nhóm nội dung theo ID.
            <article __id={'chat-message-' + message.id} className={message.role === 'user' ? 'bubble mine' : 'bubble'} key={message.id}>{/* Giữ khóa React theo ID tin nhắn. */}
              <strong __id={'chat-message-author-' + message.id}>{message.role === 'user' ? 'Bạn' : 'Trợ lý'}</strong>{/* Ghi người gửi tin nhắn. */}
              {message.role === 'user'
                ? <p __id={'chat-message-text-' + message.id}>{message.text_chat}</p>
                : <ChatAnswer messageId={message.id} text={message.text_chat} />}{/* Gom nguồn cho câu trả lời của trợ lý. */}
            </article> // Kết thúc một bong bóng.
          ), // Kết thúc hàm tạo tin nhắn.
        )}{/* Kết thúc các tin nhắn. */}
        <div __id="chat-history-end" ref={lastMessage} aria-hidden="true" />{/* Mốc cuộn đến cuối cuộc trò chuyện. */}
      </section>{/* Kết thúc vùng lịch sử. */}
      {error && <p __id="chat-error" className="error chat-error" role="alert">{error}</p>}{/* Báo lý do nếu tải hoặc gửi thất bại. */}
      <form __id="chat-composer" className="composer" onSubmit={sendMessage}>{/* Ô soạn và nút gửi tin nhắn. */}
        {/* Cập nhật bản nháp theo nội dung người dùng nhập. */}
        <TextArea __id="chat-message-input" aria-label="Tin nhắn" placeholder="Nhập tin nhắn…" rows={1} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={composerKeyDown} maxLength={2000} disabled={busy} required />{/* Giới hạn nội dung và hỗ trợ nhập nhiều dòng. */}
        <Button __id="chat-send-button" type="submit" disabled={busy || !draft.trim()}>{sending ? 'Đang xử lý…' : 'Gửi'}</Button>{/* Gửi tin nhắn khi đã nhập nội dung. */}
      </form>{/* Kết thúc biểu mẫu chat. */}
    </section> // Kết thúc khung trò chuyện.
  ) // Trả cuộc trò chuyện của phiên hiện tại.
} // Kết thúc trang Chat.
