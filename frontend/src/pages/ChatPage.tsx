import { ArrowLeft, Plus, Send, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useCurrentUser } from '../services/authService'
import { useI18n } from '../i18n'
import {
  createSession, deleteSession, getSession, listSessions, sendMessage,
  type ChatMessage, type ChatSession,
} from '../services/chatService'

export default function ChatPage() {
  const { user, isLoading } = useCurrentUser()
  const { t } = useI18n()
  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Pick<ChatMessage, 'role' | 'content'>[]>([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState('')
  const bottom = useRef<HTMLDivElement>(null)

  const refresh = () => listSessions().then(setSessions).catch(() => setError(t('chat.error_load')))
  useEffect(() => { if (user) void refresh() }, [user])
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  const open = async (id: string) => {
    setActiveId(id); setError('')
    try { setMessages((await getSession(id)).messages) } catch { setError(t('chat.error_open')) }
  }

  const remove = async (id: string) => {
    await deleteSession(id)
    if (id === activeId) { setActiveId(null); setMessages([]) }
    void refresh()
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const text = input.trim()
    if (!text || streaming) return
    setInput(''); setError(''); setStreaming(true)
    try {
      let id = activeId
      if (!id) { id = (await createSession()).id; setActiveId(id) }
      setMessages((prev) => [...prev, { role: 'user', content: text }, { role: 'assistant', content: '' }])
      await sendMessage(id, text, (token) =>
        setMessages((prev) => {
          const next = [...prev]
          const last = next[next.length - 1]
          next[next.length - 1] = { ...last, content: last.content + token }
          return next
        }))
    } catch (err) {
      setError(err instanceof Error ? err.message : t('chat.error_generic'))
      setMessages((prev) => (prev[prev.length - 1]?.content === '' ? prev.slice(0, -1) : prev))
    } finally {
      setStreaming(false)
      void refresh()
    }
  }

  if (isLoading) return null
  if (!user) {
    return (
      <main className="auth-page"><div className="auth-card">
        <h1 className="serif">{t('chat.title')}</h1>
        <p>{t('chat.signin_prompt')}</p>
        <Link className="primary-button" to="/login">{t('auth.login')}</Link>
        <Link to="/signup">{t('auth.createlink')}</Link>
      </div></main>
    )
  }

  return (
    <main className="chat-layout">
      <aside className="chat-sidebar">
        <Link to="/" className="chat-back"><ArrowLeft size={14} /> {t('chat.home')}</Link>
        <button type="button" className="chat-new" onClick={() => { setActiveId(null); setMessages([]); setError('') }}><Plus size={14} /> {t('chat.new')}</button>
        <ul>
          {sessions.map((s) => (
            <li key={s.id} className={s.id === activeId ? 'active' : ''}>
              <button type="button" onClick={() => void open(s.id)}>{s.title || t('chat.new')}</button>
              <button type="button" aria-label={t('chat.delete')} onClick={() => void remove(s.id)}><Trash2 size={13} /></button>
            </li>
          ))}
        </ul>
      </aside>
      <section className="chat-main">
        <div className="chat-messages" aria-live="polite">
          {messages.length === 0 && <p className="chat-empty">{t('chat.empty')}</p>}
          {messages.map((m, i) => (
            <div key={i} className={`chat-bubble ${m.role}`}>{m.content || (streaming ? '…' : '')}</div>
          ))}
          <div ref={bottom} />
        </div>
        {error && <p className="auth-error" role="alert">{error}</p>}
        <form className="chat-input" onSubmit={submit}>
          <input value={input} onChange={(e) => setInput(e.target.value)} placeholder={t('chat.placeholder')} maxLength={4000} disabled={streaming} aria-label={t('chat.message')} />
          <button type="submit" disabled={streaming || !input.trim()} aria-label={t('chat.send')}><Send size={16} /></button>
        </form>
      </section>
    </main>
  )
}
