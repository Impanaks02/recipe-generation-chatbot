import axios from 'axios'
import type { HealthResponse } from '../types/api'
import { DEFAULT_API_TIMEOUT_MS } from './generationRequests.mjs'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  timeout: DEFAULT_API_TIMEOUT_MS,
})

export async function getHealth(): Promise<HealthResponse> {
  const response = await api.get<HealthResponse>('/api/health')
  return response.data
}
