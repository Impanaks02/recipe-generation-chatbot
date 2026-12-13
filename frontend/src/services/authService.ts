import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { api } from './api'

export type User = { id: string; name: string; email: string }
type AuthResponse = { access_token: string; user: User }

export async function fetchCurrentUser(): Promise<User | null> {
  try {
    return (await api.get<User>('/api/auth/me')).data
  } catch (error) {
    if (axios.isAxiosError(error) && error.response?.status === 401) return null
    throw error
  }
}

export async function signup(name: string, email: string, password: string): Promise<User> {
  return (await api.post<AuthResponse>('/api/auth/signup', { name, email, password })).data.user
}

export async function login(email: string, password: string): Promise<User> {
  return (await api.post<AuthResponse>('/api/auth/login', { email, password })).data.user
}

export async function logout(): Promise<void> {
  await api.post('/api/auth/logout')
}

/** Turns an API error into a message that is safe to show to the user. */
export function authErrorMessage(error: unknown, t: (key: string) => string): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg).replace(/^Value error, /, '')
    if (!error.response) return t('error.network')
  }
  return t('error.generic')
}

export function useCurrentUser() {
  const client = useQueryClient()
  const query = useQuery({ queryKey: ['me'], queryFn: fetchCurrentUser, staleTime: 5 * 60_000, retry: false })
  return { user: query.data ?? null, isLoading: query.isPending, setUser: (user: User | null) => client.setQueryData(['me'], user) }
}
