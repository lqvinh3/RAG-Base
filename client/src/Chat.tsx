import { useCallback, useEffect, useRef, useState } from 'react'
import { api, errorMessage } from './api'
import type { ChatSession } from './api'
import ChatSessionList from './components/ChatSessionList'
import ChatThread from './components/ChatThread'
import ConfirmDialog from './components/ConfirmDialog'
import { useSession } from './sessionContext'

const sessionsPath = '/chat/sessions'

// Ghép danh sách phiên bên trái với khung trò chuyện của phiên đang chọn.
export default function Chat() {
  const { request, signingOut } = useSession()
  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<ChatSession | null>(null)
  const [deleteError, setDeleteError] = useState('')
  const mutation = useRef<AbortController | null>(null)
  const disabled = loading || pending || signingOut
  const selectedSession = sessions.find((item) => item.id === selectedId) ?? null

  // Tải danh sách của tài khoản và mở phiên mới nhất.
  useEffect(() => {
    const controller = new AbortController()
    void request((token, signal) => api<ChatSession[]>(sessionsPath, { signal }, token), controller.signal)
      .then((items) => {
        if (controller.signal.aborted) return
        setSessions(items)
        setSelectedId(items[0]?.id ?? null)
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(reason))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => {
      controller.abort()
      mutation.current?.abort()
    }
  }, [request])

  // Dùng chung trạng thái chờ để các nút thay đổi danh sách không gửi trùng.
  async function changeSessions(change: (signal: AbortSignal) => Promise<void>, reportError = setError) {
    if (disabled || mutation.current) return false
    const controller = new AbortController()
    mutation.current = controller
    setPending(true)
    reportError('')
    try {
      await change(controller.signal)
      return !controller.signal.aborted
    } catch (reason) {
      if (!controller.signal.aborted) reportError(errorMessage(reason))
      return false
    } finally {
      mutation.current = null
      if (!controller.signal.aborted) setPending(false)
    }
  }

  // Mở phiên mới sau khi nhận được mã do server cấp.
  function createSession() {
    void changeSessions(async (signal) => {
      const created = await request(
        (token, requestSignal) => api<ChatSession>(sessionsPath, { method: 'POST', signal: requestSignal }, token), signal,
      )
      if (signal.aborted) return
      setSessions((items) => [created, ...items])
      setSelectedId(created.id)
    })
  }

  // Đổi tên ở đúng dòng đã chỉnh rồi giữ phiên đang mở.
  function renameSession(id: number, name: string) {
    return changeSessions(async (signal) => {
      const updated = await request((token, requestSignal) => api<ChatSession>(sessionsPath + '/' + id, {
        method: 'PATCH', body: JSON.stringify({ name }), signal: requestSignal,
      }, token), signal)
      if (!signal.aborted) setSessions((items) => items.map((item) => item.id === id ? { ...item, name: updated.name } : item))
    })
  }

  // Đồng bộ số lượt từ server khi mở, gửi tin hoặc dọn phiên.
  const updateTurns = useCallback((id: number, count: number) => {
    setSessions((items) => items.map((item) => item.id === id ? { ...item, turn_count: count } : item))
  }, [])

  // Chỉ bỏ phiên khỏi danh sách sau khi server xóa cả phiên và tin nhắn.
  function deleteSession() {
    if (!deleteTarget) return
    const id = deleteTarget.id
    void changeSessions(async (signal) => {
      await request((token, requestSignal) => api<void>(sessionsPath + '/' + id, {
        method: 'DELETE', signal: requestSignal,
      }, token), signal)
      if (signal.aborted) return
      const remaining = sessions.filter((item) => item.id !== id)
      setSessions(remaining)
      setSelectedId((current) => current === id ? remaining[0]?.id ?? null : current)
      setDeleteTarget(null)
    }, setDeleteError)
  }

  return (
    <section __id="chat-page" className="chat-layout">
      <ChatSessionList sessions={sessions} selectedId={selectedId} loading={loading} disabled={disabled} error={error}
        onCreate={createSession} onSelect={setSelectedId} onRename={renameSession}
        onDelete={(item) => { setDeleteError(''); setDeleteTarget(item) }} />
      <ChatThread key={selectedId ?? 'empty'} session={selectedSession} selecting={loading} onTurnsChanged={updateTurns} />
      {deleteTarget && !signingOut && (
        <ConfirmDialog question={'Bạn có muốn xóa phiên "' + deleteTarget.name + '" không?'}
          description="Phiên này và toàn bộ tin nhắn bên trong sẽ bị xóa vĩnh viễn."
          pending={pending} error={deleteError} onCancel={() => setDeleteTarget(null)} onConfirm={deleteSession} />
      )}
    </section>
  )
}
