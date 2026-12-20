import type { VectorDbJob } from '../fileApi'

// Hiển thị thanh xanh và số phần trăm bên dưới trong từng nhóm PDF.
export default function VectorDbProgress({ job }: { job: VectorDbJob }) {
  const id = 'saved-pdf-vector-progress-' + job.fileId
  return (
    <div __id={id} className="vector-db-progress">
      <progress __id={id + '-bar'} value={job.percent} max={100} aria-label="Tiến độ tạo dữ liệu vector" />
      <p __id={id + '-percent'} className="vector-db-percent" aria-hidden="true">{job.percent}%</p>
      {job.savedChunks != null && job.totalChunks != null && (
        <p __id={id + '-chunks'} className="pdf-hint">Đã tạo {job.savedChunks} / {job.totalChunks} chunk</p>
      )}
      <p __id={id + '-status'} className={job.status === 'failed' ? 'error' : 'pdf-hint'} role="status">{job.message}</p>
    </div>
  )
}
