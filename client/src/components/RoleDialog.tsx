import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../api'
import { ROLE_LABELS } from '../roles'
import type { RoleId } from '../roles'
import Button from './Button'
import Checkbox from './Checkbox'

type RoleDialogProps = {
  title: string
  availableRoles: RoleId[]
  selectedRoles: RoleId[]
  onClose: () => void
  onSave: (roles: RoleId[], signal: AbortSignal) => Promise<void>
}

// Dùng chung modal chỉnh role của PDF và tài khoản.
export default function RoleDialog({ title, availableRoles, selectedRoles, onClose, onSave }: RoleDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const saving = useRef<AbortController | null>(null)
  const titleId = useId()
  const [roles, setRoles] = useState(selectedRoles)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  // Mở modal gốc để trình duyệt quản lý tiêu điểm và phím Escape.
  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => {
      saving.current?.abort()
      element?.close()
    }
  }, [])

  // Chỉ đóng sau khi máy chủ đã lưu thành công.
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving.current) return
    const request = new AbortController()
    saving.current = request
    setPending(true)
    setError('')
    try {
      await onSave(roles, request.signal)
      if (!request.signal.aborted) onClose()
    } catch (reason) {
      if (!request.signal.aborted) setError(errorMessage(reason))
    } finally {
      saving.current = null
      if (!request.signal.aborted) setPending(false)
    }
  }

  return (
    <dialog __id="role-dialog" className="confirm-dialog role-dialog" ref={dialog} aria-labelledby={titleId} onCancel={(event) => {
      event.preventDefault()
      if (!pending) onClose()
    }}>
      <h2 __id="role-dialog-title" id={titleId}>{title}</h2>
      <form __id="role-dialog-form" onSubmit={save}>
        <div __id="role-dialog-options" className="role-dialog-options">
          {availableRoles.map((role) => (
            <Checkbox __id={'role-checkbox-' + role} key={role} label={ROLE_LABELS[role] ?? String(role)}
              disabled={pending} checked={roles.includes(role)}
              onChange={(event) => {
                const checked = event.currentTarget.checked
                setRoles((previous) => checked ? [...previous, role] : previous.filter((item) => item !== role))
              }} />
          ))}
        </div>
        {error && <p __id="role-dialog-error" className="error" role="alert">{error}</p>}
        <div __id="role-dialog-actions" className="confirm-dialog-actions">
          <Button __id="role-dialog-cancel" variant="secondary" disabled={pending} onClick={onClose}>Hủy</Button>
          <Button __id="role-dialog-save" type="submit" disabled={pending}>{pending ? 'Đang lưu…' : 'Save'}</Button>
        </div>
      </form>
    </dialog>
  )
}
