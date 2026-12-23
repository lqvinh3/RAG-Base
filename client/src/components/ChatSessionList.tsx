import { useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import type { ChatSession } from '../api'
import { formatFileDate } from '../fileFormat'
import Button from './Button'
import TextBox from './TextBox'

type ChatSessionListProps = {
  sessions: ChatSession[]
  selectedId: number | null
  loading: boolean
  disabled: boolean
  error: string
  onCreate: () => void
  onSelect: (id: number) => void
  onRename: (id: number, name: string) => Promise<boolean>
  onDelete: (session: ChatSession) => void
}

// Hiển thị, chọn và sửa tên phiên trong cột bên trái.
export default function ChatSessionList({
  sessions, selectedId, loading, disabled, error, onCreate, onSelect, onRename, onDelete,
}: ChatSessionListProps) {
  const [editing, setEditing] = useState<number | null>(null)
  const [name, setName] = useState('')
  // Sắp xếp theo ID tạo để phiên mới luôn nằm cuối danh sách.
  const orderedSessions = [...sessions].sort((first, second) => first.id - second.id)

  // Dùng cùng thao tác đổi tên cho nhấp đúp và phím F2.
  function startRename(session: ChatSession) {
    setEditing(session.id)
    setName(session.name)
  }

  function renameWithKeyboard(event: KeyboardEvent, session: ChatSession) {
    if (event.key !== 'F2') return
    event.preventDefault()
    startRename(session)
  }

  // Giữ ô nhập nếu máy chủ chưa lưu được tên.
  async function saveName(event: FormEvent<HTMLFormElement>, session: ChatSession) {
    event.preventDefault()
    const next = name.trim()
    if (!next || disabled) return
    if (next === session.name || await onRename(session.id, next)) setEditing(null)
  }

  return (
    <aside __id="chat-sessions" className="panel chat-sessions" aria-labelledby="chat-sessions-heading">
      <header __id="chat-sessions-header" className="chat-sessions-header">
        <h2 __id="chat-sessions-title" id="chat-sessions-heading">Phiên Chat</h2>
        <Button __id="chat-session-create" compact disabled={disabled} onClick={onCreate}>Tạo phiên mới</Button>
      </header>
      {error && <p __id="chat-sessions-error" className="error" role="alert">{error}</p>}
      {!error && loading && <p __id="chat-sessions-loading" className="chat-session-date" role="status">Đang tải phiên…</p>}
      {!error && !loading && sessions.length === 0 && <p __id="chat-sessions-empty" className="chat-session-date">Chưa có phiên chat.</p>}
      <ul __id="chat-sessions-list" className="chat-sessions-list">
        {orderedSessions.map((session) => (
          <li __id={'chat-session-' + session.id} key={session.id} aria-disabled={disabled || undefined}
            className={selectedId === session.id ? 'chat-session chat-session-active' : 'chat-session'}
            onClick={() => { if (!disabled) onSelect(session.id) }}>
            <div __id={'chat-session-info-' + session.id} className="chat-session-info">
              {editing === session.id ? (
                <form __id={'chat-session-edit-' + session.id} className="chat-session-edit"
                  onClick={(event) => event.stopPropagation()} onSubmit={(event) => saveName(event, session)}>
                  <TextBox __id={'chat-session-name-input-' + session.id} id={'chat-session-name-' + session.id}
                    label="Tên phiên" value={name} maxLength={100} required autoFocus disabled={disabled}
                    onFocus={(event) => event.target.select()} onChange={(event) => setName(event.target.value)}
                    onKeyDown={(event) => { if (event.key === 'Escape' && !disabled) setEditing(null) }} />
                  <Button __id={'chat-session-save-name-' + session.id} compact variant="secondary" type="submit"
                    disabled={disabled || !name.trim()}>Lưu</Button>
                </form>
              ) : (
                <Button __id={'chat-session-select-' + session.id} variant="plain" className="chat-session-name"
                  title="Nhấp đúp hoặc nhấn F2 để sửa tên" aria-current={selectedId === session.id ? 'true' : undefined}
                  disabled={disabled} onDoubleClick={() => startRename(session)}
                  onKeyDown={(event) => renameWithKeyboard(event, session)}>{session.name}</Button>
              )}
              <p __id={'chat-session-summary-' + session.id} className="chat-session-summary">
                <strong __id={'chat-session-code-' + session.id} className="chat-session-code">Mã phiên {session.code}</strong>
                <span __id={'chat-session-turn-count-' + session.id} className="chat-session-turn-count">
                  {session.turn_count ?? 0} lượt chat
                </span>
              </p>
              <p __id={'chat-session-date-' + session.id} className="chat-session-date">Tạo lúc {formatFileDate(session.creteAt)}</p>
            </div>
            <Button __id={'chat-session-delete-' + session.id} variant="danger" compact
              aria-label={'Xóa phiên ' + session.code} disabled={disabled}
              onClick={(event) => {
                event.stopPropagation() // Xác nhận xóa ngay tại hàng này mà không chuyển phiên.
                onDelete(session)
              }}>Xóa</Button>
          </li>
        ))}
      </ul>
    </aside>
  )
}
