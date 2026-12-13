import { api } from './api'
import { createSseParser } from './sseParser.mjs'
import { getLanguage } from '../i18n/languageState'
import { translate } from '../i18n'

export type ChatMessage = { id: string; role: 'user' | 'assistant'; content: string; created_at: string }
export type ChatSession = { id: string; title: string | null; context: Record<string, unknown>; created_at: string; updated_at: string }
export type ChatSessionDetail = ChatSession & { messages: ChatMessage[] }

const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export const listSessions = async () => (await api.get<ChatSession[]>('/api/chat/sessions')).data
export const getSession = async (id: string) => (await api.get<ChatSessionDetail>(`/api/chat/sessions/${id}`)).data
export const createSession = async (context: Record<string, unknown> = {}) =>
  (await api.post<ChatSession>('/api/chat/sessions', { context })).data
export const deleteSession = async (id: string) => { await api.delete(`/api/chat/sessions/${id}`) }

/**
 * Sends a message and streams the reply. `onToken` fires for every text fragment.
 * Resolves when the reply is complete; rejects with a readable Error on failure.
 */
export async function sendMessage(sessionId: string, content: string, onToken: (text: string) => void, signal?: AbortSignal): Promise<void> {
  const response = await fetch(`${baseURL}/api/chat/sessions/${sessionId}/messages`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'Accept-Language': getLanguage() },
    body: JSON.stringify({ content }),
    signal,
  })
  if (!response.ok || !response.body) {
    let detail = translate(getLanguage(), 'chat.unreachable')
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch { /* keep default */ }
    throw new Error(response.status === 401 ? translate(getLanguage(), 'chat.signin_required') : detail)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  const parser = createSseParser()
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    for (const { event, data } of parser.push(decoder.decode(value, { stream: true }))) {
      if (event === 'token') onToken(data.text)
      else if (event === 'error') throw new Error(data.detail)
    }
  }
}
