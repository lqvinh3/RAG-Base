import { useEffect, useRef, useState } from 'react' // Quản lý phiên, tệp được chọn và tiến độ tải.
import type { DragEvent } from 'react' // Khai báo các sự kiện kéo thả.

import { api, errorMessage } from './api' // Dùng API danh sách và thông báo lỗi.
import { useSession } from './sessionContext' // Dùng cùng phiên với thanh tài khoản và Chat.
import Button from './components/Button' // Dùng nút chung để lưu tệp.
import ConfirmDialog from './components/ConfirmDialog' // Hỏi xác nhận trước khi xóa PDF.
import FilePicker from './components/FilePicker' // Nhận PDF từ hộp thoại trình duyệt.
import PdfFileInfo from './components/PdfFileInfo' // Hiển thị thông tin và nút xem nhỏ.
import type { PdfDetails } from './components/PdfFileInfo' // Dùng chung kiểu metadata của tệp.
import RoleDialog from './components/RoleDialog'
import SavedPdfList from './components/SavedPdfList' // Hiển thị PDF đã được máy chủ xác nhận.
import UploadProgress from './components/UploadProgress' // Hiển thị tiến độ truyền và trạng thái ghi.
import { deleteSavedPdf, fetchSavedPdf, resumeVectorDb, savePdf, savePdfRoles } from './fileApi' // Tải, mở, tiếp tục và xóa PDF theo quyền của tài khoản.
import type { SavedPdf, VectorDbJob } from './fileApi' // Nhận các bản ghi và tiến độ xử lý PDF.
import { ROLE } from './roles'
import type { RoleId } from './roles'

type Selection = PdfDetails & { file: File } // Giữ tệp gốc cạnh metadata để gửi khi người dùng bấm lưu.
const MAX_UPLOAD_BYTES = 128 * 1024 * 1024 // Dùng cùng giới hạn dung lượng với FastAPI.

// Hiển thị vùng nạp PDF và danh sách tệp riêng của người đang đăng nhập.
export default function NapDuLieu() { // Điều phối luồng chọn, xem và lưu tệp.
  const [selection, setSelection] = useState<Selection | null>(null) // Giữ PDF đang xem và thông tin của nó.
  const { session, signingOut, request } = useSession() // Đọc phiên của ứng dụng mà không lưu token riêng.
  const owner = session?.phone // Theo dõi tài khoản mà danh sách đang hiển thị.
  const [library, setLibrary] = useState<{ owner: string; files: SavedPdf[] } | null>(null) // Gắn danh sách riêng với một tài khoản.
  const activeLibrary = library?.owner === owner ? library : null // Không hiện danh sách của tài khoản trước dù đang chờ tải.
  const [vectorProgress, setVectorProgress] = useState<{ owner: string; jobs: VectorDbJob[] } | null>(null)
  const [resumingFileId, setResumingFileId] = useState<number | null>(null)
  const [progress, setProgress] = useState<number | null>(null) // Theo dõi tiến độ lượt tải hiện tại.
  const [savedSelectionId, setSavedSelectionId] = useState<number | null>(null) // Giữ ID khi máy chủ đã lưu tệp đang chọn.
  const [error, setError] = useState('') // Hiển thị lỗi chọn, lưu hoặc mở tệp.
  const [roleTarget, setRoleTarget] = useState<SavedPdf | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<SavedPdf | null>(null) // Giữ PDF đang chờ xác nhận xóa.
  const [deleting, setDeleting] = useState(false) // Khóa hộp thoại trong lúc máy chủ xử lý.
  const [deleteError, setDeleteError] = useState('') // Báo lỗi bên trong hộp thoại xác nhận.
  const [deleteNotice, setDeleteNotice] = useState('') // Xác nhận xóa ngay trong danh sách.
  const [dragging, setDragging] = useState(false) // Đổi kiểu khi có tệp được kéo vào.
  const readId = useRef(0) // Bỏ qua kết quả đọc của tệp không còn được chọn.
  const preview = useRef<string | null>(null) // Giữ URL của bản xem cục bộ để thu hồi.
  const uploading = useRef<AbortController | null>(null) // Chặn lượt tải trùng và cho phép hủy khi rời trang.
  const deletingRequest = useRef<AbortController | null>(null) // Chặn yêu cầu xóa trùng và dọn khi rời trang.
  const resumeRequest = useRef<AbortController | null>(null) // Giữ lượt tiếp tục đang chờ server.
  const vectorRevision = useRef(0) // Bỏ kết quả poll bắt đầu trước khi một lượt tiếp tục được xác nhận.

  if (library && library.owner !== owner) { // Xóa dữ liệu của tài khoản cũ trước khi dựng lại trang.
    setLibrary(null) // Bỏ danh sách PDF riêng tư khỏi bộ nhớ.
    setSavedSelectionId(null) // Bỏ xác nhận tải của tài khoản đã đóng phiên.
    setRoleTarget(null) // Đóng modal role của tài khoản cũ.
    setDeleteTarget(null) // Đóng hộp thoại đang giữ tệp của tài khoản trước.
    setDeleteNotice('') // Bỏ thông báo của tài khoản trước.
  } // Kết thúc dọn dữ liệu sau khi tài khoản thay đổi.

  // Tải danh sách khi người dùng đăng nhập hoặc đổi tài khoản.
  useEffect(() => { // Theo dõi tài khoản thay vì theo dõi token sau mỗi lần làm mới.
    if (!owner || signingOut) return // Chỉ tải danh sách khi còn phiên đăng nhập.
    const controller = new AbortController() // Hủy lượt đọc khi rời trang hoặc đổi tài khoản.

    // Đọc danh sách PDF bằng phiên đã được chia sẻ.
    async function loadLibrary(account: string) { // Giữ kết quả gắn với tài khoản bắt đầu yêu cầu.
      try { // Đọc PDF của người dùng đã đăng nhập.
        const files = await request((token, signal) => api<SavedPdf[]>('/files', { signal }, token), controller.signal) // Dùng cùng cơ chế làm mới với Chat.
        setLibrary({ owner: account, files }) // Chỉ hiển thị kết quả của phiên hiện tại.
      } catch (reason) { // Không hiện lỗi khi yêu cầu bị hủy vì đăng xuất.
        if (!(reason instanceof DOMException && reason.name === 'AbortError')) { // Lượt tải kết thúc do lỗi thực tế.
          setLibrary({ owner: account, files: [] }) // Bỏ trạng thái đang tải nếu API trả lỗi.
          setError(errorMessage(reason)) // Hiển thị lỗi danh sách.
        } // Kết thúc cập nhật khi lỗi.
      } // Kết thúc đọc danh sách.
    } // Kết thúc hàm tải PDF đã lưu.

    void loadLibrary(owner) // Nạp danh sách của tài khoản vừa đăng nhập.
    // Hủy yêu cầu cũ khi tài khoản đổi hoặc trang bị gỡ.
    return () => controller.abort() // Không nhận kết quả của trang hoặc phiên đã đóng.
  }, [owner, request, signingOut]) // Không tải lại khi chỉ thay access token.

  // Đọc tiến độ định kỳ khi thư viện mở. Hủy timer và yêu cầu khi đổi phiên.
  useEffect(() => {
    if (!owner || signingOut) return
    const controller = new AbortController()
    let timer: number | undefined
    async function refreshJobs(account: string) {
      const revision = vectorRevision.current
      try {
        const jobs = await request((token, signal) => api<VectorDbJob[]>('/files/vector-db', { signal }, token), controller.signal)
        if (!controller.signal.aborted && revision === vectorRevision.current) setVectorProgress({ owner: account, jobs })
      } catch {
        // Giữ tiến độ gần nhất và đọc lại sau khi kết nối phục hồi.
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(() => void refreshJobs(account), 5000)
      }
    }
    void refreshJobs(owner)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [owner, request, signingOut])

  // Dọn bản xem trước và các yêu cầu đang chạy khi rời trang.
  useEffect(() => { // Gắn tài nguyên cục bộ theo vòng đời trang.
    // Hủy lượt tải đang truyền và thu hồi URL xem trước.
    return () => { // Dọn riêng tài nguyên của trang Nạp Dữ liệu.
      uploading.current?.abort() // Hủy truyền PDF nếu trang đã đóng.
      deletingRequest.current?.abort() // Dừng chờ phản hồi xóa trên trang đã đóng.
      resumeRequest.current?.abort() // Dừng chờ phản hồi tiếp tục trên trang đã đóng.
      readId.current += 1 // Bỏ kết quả đọc PDF cũ.
      if (preview.current) URL.revokeObjectURL(preview.current) // Xóa địa chỉ xem cục bộ.
    } // Kết thúc dọn trạng thái.
  }, []) // Chỉ đăng ký thao tác dọn một lần.

  // Báo lỗi thao tác trừ khi yêu cầu bị hủy do rời trang hoặc đăng xuất.
  function reportFileError(reason: unknown) { // Không hiển thị thông báo lỗi cho việc hủy có chủ đích.
    if (!(reason instanceof DOMException && reason.name === 'AbortError')) setError(errorMessage(reason)) // Giữ lỗi thao tác cạnh các nút.
  } // Kết thúc cập nhật lỗi.

  // Gửi yêu cầu tiếp tục ngay từ thư viện và hiện mốc tiến độ server trả về.
  async function resumeFile(file: SavedPdf) {
    if (!owner || signingOut || resumeRequest.current) return
    const controller = new AbortController()
    resumeRequest.current = controller
    setResumingFileId(file.id)
    setError('')
    try {
      const job = await request((token, signal) => resumeVectorDb(file.id, token, signal), controller.signal)
      if (controller.signal.aborted) return
      vectorRevision.current += 1
      setVectorProgress((previous) => ({
        owner,
        jobs: [...(previous?.owner === owner ? previous.jobs.filter((item) => item.fileId !== file.id) : []), job],
      }))
    } catch (reason) {
      if (!controller.signal.aborted) reportFileError(reason)
    } finally {
      resumeRequest.current = null
      if (!controller.signal.aborted) setResumingFileId(null)
    }
  }

  // Đọc đúng một PDF từ hộp thoại hoặc vùng kéo thả.
  async function readSelection(files: File[]) { // Chuẩn bị tệp và thông tin xem trước.
    if (!files.length || uploading.current) return // Giữ nguyên tệp khi đang tải lên máy chủ.
    const id = ++readId.current // Đánh dấu lần chọn tệp mới.
    setError('') // Xóa lỗi của lần trước.
    setSavedSelectionId(null) // Tệp mới chưa được lưu vào SQLite.
    if (preview.current) { // Dọn bản xem trước của tệp cũ.
      URL.revokeObjectURL(preview.current) // Giải phóng địa chỉ cũ.
      preview.current = null // Bỏ tham chiếu đã thu hồi.
    } // Kết thúc dọn bản xem cũ.
    if (files.length !== 1) { // Chỉ xử lý một tài liệu mỗi lần.
      setSelection(null) // Xóa kết quả trước đó.
      setError('Vui lòng chọn một tệp PDF mỗi lần.') // Báo lại cách chọn.
      return // Chờ người dùng chọn lại.
    } // Kết thúc kiểm tra số tệp.
    const file = files[0] // Giữ chính tệp gốc để xem và lưu.
    const pending = { file, name: file.name, size: file.size, pages: null } // Hiển thị tên và dung lượng ngay.
    if (!/\.pdf$/i.test(file.name)) { // Kiểm tra đuôi giống điều kiện của máy chủ.
      setSelection({ ...pending, error: 'Vui lòng chọn tệp PDF.' }) // Báo lỗi khi tệp không đúng định dạng.
      return // Không chuyển tệp sai định dạng cho PDF.js.
    } // Kết thúc kiểm tra định dạng.
    setSelection(pending) // Hiển thị trạng thái đang đọc.
    try { // Đọc PDF ngay trong trình duyệt.
      const { countPdfPages } = await import('./pdf') // Chỉ tải bộ đọc khi người dùng chọn PDF.
      const pages = await countPdfPages(file) // Xác định số trang để xem trước.
      if (id !== readId.current) return // Không ghi đè thông tin tệp đã chọn sau đó.
      const previewUrl = URL.createObjectURL(file.slice(0, file.size, 'application/pdf')) // Tạo địa chỉ mở PDF cục bộ.
      preview.current = previewUrl // Giữ URL để dọn khi đổi tệp.
      setSelection({ ...pending, pages, previewUrl }) // Bật nút xem và cho phép lưu.
    } catch (reason) { // Báo PDF hỏng hoặc cần mật khẩu.
      const message = reason instanceof Error && reason.name === 'PasswordException' ? 'Tệp PDF này yêu cầu mật khẩu.' : 'Không đọc được số trang của tệp PDF này.' // Chọn thông báo phù hợp.
      if (id === readId.current) setSelection({ ...pending, error: message }) // Chỉ cập nhật tệp đang được chọn.
    } // Kết thúc đọc tệp.
  } // Kết thúc chuẩn bị PDF.

  // Lưu PDF và thêm vào danh sách sau khi nhận bản ghi đã được máy chủ xác nhận.
  async function uploadSelection() { // Chỉ chạy khi tệp hợp lệ và đã đăng nhập.
    if (!owner || !activeLibrary || signingOut || !selection?.previewUrl || uploading.current || savedSelectionId !== null) return // Chỉ lưu PDF trong phiên đã sẵn sàng.
    if (selection.size > MAX_UPLOAD_BYTES) { // Báo lỗi trước khi chuyển tệp quá lớn.
      setError('Tệp vượt quá giới hạn 128 MiB.') // Giữ tệp để người dùng vẫn có thể xem.
      return // Không gửi quá giới hạn của máy chủ.
    } // Kết thúc kiểm tra dung lượng.
    const controller = new AbortController() // Cho phép dừng tải khi rời trang.
    uploading.current = controller // Khóa lượt tải ngay trước khi gửi.
    setError('') // Xóa lỗi của lần tải trước.
    setProgress(0) // Hiển thị thanh tiến độ ngay khi bắt đầu.
    try { // Gửi tệp gốc và chờ máy chủ lưu xong.
      const record = await request((token, signal) => savePdf(selection.file, token, setProgress, signal), controller.signal) // Gắn truyền PDF với trang và phiên dùng chung.
      if (controller.signal.aborted) return // Không cập nhật trang đã rời đi.
      setSavedSelectionId(record.id) // Xác nhận cả tệp và bản ghi đã lưu.
      setLibrary((previous) => ({ owner, files: [...(previous?.owner === owner ? previous.files.filter((file) => file.id !== record.id) : []), record] })) // Chỉ thêm tệp vào danh sách đúng tài khoản.
    } catch (reason) { // Báo lỗi mà không thêm nhóm PDF.
      if (!controller.signal.aborted) reportFileError(reason) // Chỉ hiển thị lỗi nếu trang còn mở.
    } finally { // Dừng thanh tiến độ và mở lại bộ chọn.
      uploading.current = null // Bỏ khóa lượt tải hiện tại.
      if (!controller.signal.aborted) setProgress(null) // Kết thúc trạng thái đang truyền.
    } // Kết thúc lưu PDF.
  } // Kết thúc thao tác lưu.

  // Mở một tab từ thao tác bấm rồi tải PDF đã lưu bằng Bearer token.
  async function openSavedFile(file: SavedPdf) { // Giữ token bên ngoài địa chỉ PDF.
    const tab = window.open('about:blank', '_blank') // Tạo tab ngay lúc người dùng bấm để tránh bị coi là cửa sổ bật lên.
    if (!tab) { // Trình duyệt có thể đang chặn tab mới.
      setError('Hãy cho phép mở tab mới để xem tệp PDF.') // Báo cách mở tài liệu.
      return // Không tải nội dung nếu không có tab để hiển thị.
    } // Kết thúc kiểm tra tab.
    tab.opener = null // Cắt liên kết điều khiển ngược từ tab PDF.
    setError('') // Xóa lỗi của lần mở trước.
    let url: string | undefined // Giữ URL để dọn khi tab đóng hoặc gặp lỗi.
    try { // Tải nội dung bằng access token của đúng tài khoản.
      const blob = await request((token, signal) => fetchSavedPdf(file.id, token, signal)) // Dừng đọc PDF nếu phiên được đóng.
      if (tab.closed) return // Bỏ dữ liệu nếu tab đã bị đóng trong lúc tải.
      url = URL.createObjectURL(blob) // Tạo địa chỉ xem PDF không chứa token.
      tab.location.replace(url) // Hiển thị PDF trong tab vừa mở.
      // Thu hồi URL khi người dùng đóng tab xem tệp.
      const checkTab = window.setInterval(() => { // Giữ URL khi tab PDF còn dùng.
        if (!tab.closed) return // Chưa dọn nếu người dùng đang xem.
        if (url) URL.revokeObjectURL(url) // Giải phóng dung lượng của bản xem.
        window.clearInterval(checkTab) // Dừng kiểm tra sau khi đã thu hồi.
      }, 1_000) // Kiểm tra mỗi giây trong khi tab còn mở.
    } catch (reason) { // Đóng tab trống khi không tải được nội dung.
      if (url) URL.revokeObjectURL(url) // Dọn URL đã tạo nhưng chưa mở được.
      tab.close() // Không để tab rỗng khi gặp lỗi.
      reportFileError(reason) // Hiển thị lỗi trên trang Nạp Dữ liệu.
    } // Kết thúc mở tệp đã lưu.
  } // Kết thúc luồng xem tài liệu.

  // Mở xác nhận cho đúng PDF được chọn trong danh sách.
  function askToDelete(file: SavedPdf) { // Chờ người dùng chọn Có trước khi gọi API.
    setDeleteError('') // Bỏ lỗi từ lần mở trước.
    setDeleteNotice('') // Dọn thông báo xóa đã hiển thị.
    setDeleteTarget(file) // Hiển thị tên tệp được chọn.
  } // Kết thúc mở hộp thoại xác nhận.

  // Xóa PDF sau khi người dùng xác nhận và cập nhật danh sách khi có phản hồi.
  async function confirmDelete() { // Giữ mục đang hiển thị trong lúc chờ máy chủ.
    if (!owner || !activeLibrary || signingOut || !deleteTarget || deletingRequest.current) return // Chỉ gửi một yêu cầu cho phiên hiện tại.
    const file = deleteTarget // Giữ đúng ID và tên tệp tại thời điểm bấm Có.
    const controller = new AbortController() // Dừng chờ nếu trang được gỡ.
    deletingRequest.current = controller // Khóa ngay để hai lần bấm không tạo hai yêu cầu.
    setDeleting(true) // Khóa hai nút khi máy chủ xử lý.
    setDeleteError('') // Cho thử lại sau khi lỗi đã được đọc.
    try { // Gửi yêu cầu bằng phiên có thể tự làm mới token.
      await request((token, signal) => deleteSavedPdf(file.id, token, signal), controller.signal) // Chờ máy chủ xác nhận xóa.
      setLibrary((previous) => previous?.owner === owner ? { ...previous, files: previous.files.filter((item) => item.id !== file.id) } : previous) // Bỏ đúng mục trong danh sách hiện tại.
      setSavedSelectionId((previous) => previous === file.id ? null : previous) // Cho phép tải lại bản cục bộ vừa bị xóa.
      setDeleteTarget(null) // Đóng modal sau khi thao tác hoàn tất.
      setDeleteNotice('Đã xóa "' + file.fileName + file.extention + '".') // Báo tệp nào đã được xóa.
    } catch (reason) { // Giữ hộp thoại mở nếu có lỗi thực tế.
      if (!(reason instanceof DOMException && reason.name === 'AbortError')) setDeleteError(errorMessage(reason)) // Báo lỗi bên cạnh hai lựa chọn.
    } finally { // Mở lại nút nếu lượt xóa không hoàn tất.
      deletingRequest.current = null // Bỏ khóa yêu cầu sau khi đã nhận kết quả.
      if (!controller.signal.aborted) setDeleting(false) // Chỉ cập nhật trạng thái nếu trang còn mở.
    } // Kết thúc giao tiếp với máy chủ.
  } // Kết thúc thao tác xóa.

  // Đánh dấu vùng nhận tệp khi kéo PDF vào.
  function dragOver(event: DragEvent<HTMLDivElement>) { // Xử lý thao tác kéo tệp từ máy.
    if (!event.dataTransfer.types.includes('Files')) return // Bỏ qua nội dung kéo không phải tệp.
    event.preventDefault() // Ngăn trình duyệt điều hướng sang tệp vừa kéo.
    event.dataTransfer.dropEffect = uploading.current ? 'none' : 'copy' // Chặn thả tệp khác khi đang lưu.
    if (!uploading.current) setDragging(true) // Tô sáng vùng có thể nhận tệp.
  } // Kết thúc xử lý kéo qua.

  // Tắt trạng thái kéo khi con trỏ rời hẳn vùng nhận tệp.
  function dragLeave(event: DragEvent<HTMLDivElement>) { // Bỏ qua di chuyển giữa các phần tử con.
    if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setDragging(false) // Trả vùng nhận về kiểu bình thường.
  } // Kết thúc rời vùng thả.

  // Dùng cùng luồng đọc cho tệp kéo thả và tệp chọn từ hộp thoại.
  function dropFile(event: DragEvent<HTMLDivElement>) { // Nhận dữ liệu được thả.
    event.preventDefault() // Giữ nguyên trang hiện tại.
    setDragging(false) // Tắt trạng thái kéo.
    void readSelection(Array.from(event.dataTransfer.files)) // Đọc tệp vừa thả.
  } // Kết thúc xử lý thả tệp.

  // Cập nhật đúng dòng PDF sau khi máy chủ đã lưu các role.
  async function updateFileRoles(file: SavedPdf, roles: RoleId[], signal: AbortSignal) {
    const updated = await request((token, requestSignal) => savePdfRoles(file.id, roles, token, requestSignal), signal)
    setLibrary((current) => current && current.owner === owner
      ? { ...current, files: current.files.map((item) => item.id === file.id ? updated : item) }
      : current)
  }

  return ( // Hiển thị thư viện bên trái và trình nạp PDF bên phải.
    <div __id="pdf-upload-page" className="pdf-page">{/* Bố trí hai vùng của trang Nạp Dữ liệu. */}
      <aside __id="pdf-library" className="panel pdf-library" aria-label="PDF đã lưu">{/* Cột trái chứa các nhóm PDF có trong SQLite. */}
        <h2 __id="pdf-library-title">PDF đã lưu</h2>{/* Tiêu đề của danh sách riêng. */}
        {!signingOut && activeLibrary && deleteNotice && <p __id="pdf-delete-success" className="pdf-success" role="status">{deleteNotice}</p>}{/* Xác nhận xóa trong đúng tài khoản. */}
        {signingOut || !activeLibrary ? ( // Ẩn danh sách riêng trong lúc tải hoặc đóng phiên.
          <p __id="pdf-library-status" className="pdf-hint" role="status">{signingOut ? 'Đang đăng xuất…' : 'Đang tải danh sách…'}</p> // Hiển thị thao tác đang thực hiện.
        ) : ( // Chỉ hiện dữ liệu thuộc tài khoản hiện tại.
          <SavedPdfList files={activeLibrary.files} vectorJobs={vectorProgress?.owner === owner ? vectorProgress?.jobs ?? null : null}
            resumingFileId={resumingFileId} onResume={resumeFile} onView={openSavedFile} onSetRole={setRoleTarget} onDelete={askToDelete} /> // Mỗi nhóm dùng đúng trạng thái server trả về.
        )}{/* Kết thúc nội dung cột bên trái. */}
      </aside>{/* Kết thúc danh sách PDF đã lưu. */}
      <section __id="pdf-upload-workspace" className="workspace-page pdf-workspace">{/* Cột phải chứa vùng nạp và PDF được chọn. */}
        <h1 __id="pdf-upload-title">Nạp Dữ liệu</h1>{/* Tiêu đề trang. */}
        <div __id="pdf-upload-panel" className="panel pdf-panel">{/* Gom vùng chọn, thông tin và thao tác lưu. */}
          <div __id="pdf-drop-area" className={dragging ? 'drop-area dragging' : 'drop-area'} onDragOver={dragOver} onDragLeave={dragLeave} onDrop={dropFile}>{/* Cho phép kéo thả một PDF. */}
            <div __id="pdf-drop-instructions">{/* Nhóm hướng dẫn chọn tệp. */}
              <strong __id="pdf-drop-title">Chọn tệp PDF</strong>{/* Nhãn của vùng nạp tài liệu. */}
              <p __id="pdf-drop-description">Chọn một tệp từ máy hoặc kéo thả vào đây.</p>{/* Nêu hai cách chọn tệp. */}
            </div>{/* Kết thúc chỉ dẫn. */}
            <FilePicker __id="pdf-file-picker" accept=".pdf,application/pdf" label="Duyệt tệp" disabled={progress !== null} onFiles={readSelection} />{/* Mở hộp thoại chọn PDF. */}
          </div>{/* Kết thúc vùng nhận tài liệu. */}
          {selection && <PdfFileInfo {...selection} />}{/* Hiện thông tin và nút xem cạnh tiêu đề. */}
          {selection?.previewUrl && ( // Hiển thị thao tác lưu khi PDF đã đọc được.
            <div __id="pdf-save-actions" className="pdf-save">{/* Đặt nút lưu dưới phần thông tin. */}
              <Button __id="pdf-save-button" onClick={uploadSelection} disabled={!activeLibrary || signingOut || progress !== null || savedSelectionId !== null}>Lưu file lên server</Button>{/* Gửi tệp qua API của tài khoản. */}
            </div> // Kết thúc vùng thao tác lưu.
          )}{/* Kết thúc điều khiển theo tệp được chọn. */}
          {progress !== null && <UploadProgress percent={progress} />}{/* Hiện tiến độ đến khi máy chủ xác nhận. */}
          {session && !signingOut && savedSelectionId !== null && <p __id="pdf-upload-success" className="pdf-success" role="status">Đã tải PDF lên máy chủ thành công.</p>}{/* Chỉ báo thành công khi còn đúng phiên. */}
          {error && <p __id="pdf-upload-error" className="error" role="alert">{error}</p>}{/* Báo lỗi tải lên hoặc mở tài liệu. */}
        </div>{/* Kết thúc khung nạp dữ liệu. */}
      </section>{/* Kết thúc cột nạp tài liệu. */}
      {roleTarget && session && !signingOut && activeLibrary && (
        <RoleDialog title={'Chỉnh sửa role cho file ' + roleTarget.fileName + roleTarget.extention}
          availableRoles={session.available_roles ?? Object.values(ROLE)} selectedRoles={roleTarget.roles ?? []}
          onClose={() => setRoleTarget(null)} onSave={(roles, signal) => updateFileRoles(roleTarget, roles, signal)} />
      )}
      {deleteTarget && !signingOut && activeLibrary && ( // Chỉ mở modal cho PDF của tài khoản đang hiển thị.
        <ConfirmDialog question={'Bạn có muốn xóa file "' + deleteTarget.fileName + deleteTarget.extention + '" không?'}
          description="Thao tác này sẽ xóa PDF và dữ liệu vector. Các câu trả lời đã lưu vẫn còn trong lịch sử chat."
          pending={deleting} error={deleteError} onCancel={() => setDeleteTarget(null)} onConfirm={confirmDelete} /> // Chờ xác nhận trước khi xóa.
      )}{/* Kết thúc phần xác nhận xóa. */}
    </div> // Kết thúc bố cục hai cột.
  ) // Trả giao diện Nạp Dữ liệu.
} // Kết thúc thành phần trang.
