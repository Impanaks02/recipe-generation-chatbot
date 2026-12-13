import { useRef, useState } from 'react'
import { ImagePlus, LoaderCircle, Upload } from 'lucide-react'
import { useI18n } from '../i18n'

type Props = { onSelect: (file: File) => void; busy: boolean; progress: number }
export default function ImageUploader({ onSelect, busy, progress }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const { t } = useI18n()
  const [dragging, setDragging] = useState(false)
  const accept = (file?: File) => { if (file) onSelect(file) }
  return <div className={`dropzone ${dragging ? 'is-dragging' : ''}`} onDragOver={(e) => { e.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={(e) => { e.preventDefault(); setDragging(false); accept(e.dataTransfer.files[0]) }}>
    <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={(e) => accept(e.target.files?.[0])} />
    <div className="drop-icon">{busy ? <LoaderCircle className="spin" size={23}/> : <ImagePlus size={23}/>}</div>
    <h3 className="serif">{t('upload.title')}</h3>
    <p>{t('upload.hint')}</p>
    <button className="upload-button" disabled={busy} onClick={() => input.current?.click()}><Upload size={15}/> {busy ? t('upload.uploading', { percent: progress }) : t('upload.choose')}</button>
    {busy && <progress max="100" value={progress} aria-label={t('upload.progress')} />}
  </div>
}
