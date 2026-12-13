import axios from 'axios'
import type { HealthResponse } from '../types/api'
import { DEFAULT_API_TIMEOUT_MS } from './generationRequests.mjs'
import { getLanguage } from '../i18n/languageState'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  timeout: DEFAULT_API_TIMEOUT_MS,
  withCredentials: true, // send the HttpOnly auth cookie
})

// Tell the backend which language to answer in (translated recipes, chat replies, ingredient names).
api.interceptors.request.use((config) => { config.headers.set('Accept-Language', getLanguage()); return config })

export async function getHealth(): Promise<HealthResponse> {
  const response = await api.get<HealthResponse>('/api/health')
  return response.data
}
